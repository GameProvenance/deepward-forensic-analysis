// Compare every pair on absolute level-normalized waveform shape.
// The input manifest is tab-separated: build, key, local PCM path, rate, channels.
#include <Accelerate/Accelerate.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

constexpr int target_rate = 2000;
constexpr int max_window = 360;

struct Signal {
    std::vector<float> samples;
    std::vector<double> sum, squared;
    std::vector<float> window;
    int anchor{};
    double query_norm{};
};

struct Clip {
    std::string key;
    Signal forward, reversed;
};

Signal prepare(std::vector<float> samples) {
    Signal s;
    s.samples = std::move(samples);
    const int length = static_cast<int>(s.samples.size());
    s.sum.resize(length + 1);
    s.squared.resize(length + 1);
    for (int i = 0; i < length; ++i) {
        s.sum[i + 1] = s.sum[i] + s.samples[i];
        s.squared[i + 1] = s.squared[i] + double(s.samples[i]) * s.samples[i];
    }
    const int width = std::min(max_window, std::max(1, length * 3 / 4));
    double best = -1.0;
    for (int i = 0; i + width <= length; i += std::max(1, width / 12)) {
        double total = s.sum[i + width] - s.sum[i];
        double energy = s.squared[i + width] - s.squared[i] - total * total / width;
        if (energy > best) {
            best = energy;
            s.anchor = i;
        }
    }
    if (width >= 24 && best > 1e-12) {
        s.window.resize(width);
        float mean = float((s.sum[s.anchor + width] - s.sum[s.anchor]) / width);
        for (int i = 0; i < width; ++i) {
            s.window[i] = s.samples[s.anchor + i] - mean;
        }
        s.query_norm = std::sqrt(best);
    }
    return s;
}

Clip load_clip(const std::string& key, const std::string& path, int hz, int channels) {
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    if (!file || hz < target_rate || channels < 1) throw std::runtime_error("invalid clip " + key);
    std::streamsize size = file.tellg();
    if (size <= 0 || size % (channels * 2)) throw std::runtime_error("invalid PCM size " + key);
    file.seekg(0);
    std::vector<int16_t> raw(size / 2);
    if (!file.read(reinterpret_cast<char*>(raw.data()), size)) throw std::runtime_error("read failed " + key);
    const int frames = int(raw.size() / channels);
    const int out_frames = int(int64_t(frames) * target_rate / hz);
    std::vector<float> samples(out_frames);
    double sum_mono = 0, sum_left = 0;
    for (int i = 0; i < frames; ++i) {
        float left = raw[i * channels];
        float mono = left;
        if (channels == 2) mono = 0.5f * (left + raw[i * channels + 1]);
        sum_left += double(left) * left;
        sum_mono += double(mono) * mono;
    }
    bool mono = channels == 2 && sum_mono >= 0.04 * sum_left;
    for (int i = 0; i < out_frames; ++i) {
        int start = int(int64_t(i) * hz / target_rate);
        int end = int(int64_t(i + 1) * hz / target_rate);
        int64_t total = 0;
        for (int j = start; j < end; ++j) {
            total += raw[j * channels];
            if (mono) total += raw[j * channels + 1];
        }
        samples[i] = float(total) / ((end - start) * (mono ? 65536.0f : 32768.0f));
    }
    std::vector<float> reversed(samples.rbegin(), samples.rend());
    return {key, prepare(std::move(samples)), prepare(std::move(reversed))};
}

struct Match {
    double peak{}, full{}, coverage{};
    int offset{}, window{};
};

Match compare(const Signal& query, const Signal& target, std::vector<float>& scratch) {
    const int width = int(query.window.size());
    const int end = int(target.samples.size());
    const int query_size = int(query.samples.size());
    if (!width || width > end) return {};
    scratch.resize(end - width + 1);
    vDSP_conv(target.samples.data(), 1, query.window.data(), 1, scratch.data(), 1, scratch.size(), width);
    const int peak_index = int(std::max_element(scratch.begin(),scratch.end()) - scratch.begin());
    const double candidate_energy = target.squared[peak_index + width] - target.squared[peak_index];
    const double floor = std::max(1e-8, candidate_energy * 0.006);
    Match best;
    for (int i = 0; i + width <= end; ++i) {
        const double total = target.sum[i+width] - target.sum[i];
        const double sq = target.squared[i+width] - target.squared[i] - total * total / width;
        if (sq < floor) continue;
        const double peak = std::abs(scratch[i]) / (query.query_norm * std::sqrt(sq));
        if (peak <= std::abs(best.peak)) continue;
        best.peak = std::copysign(std::min(peak, 1.0), scratch[i]);
        best.offset = i - query.anchor;
        best.window = width;
    }
    if (!best.window) return best;
    const int a = std::max(-best.offset, 0);
    const int b = std::max(best.offset, 0);
    const int count = std::min(query_size - a, end - b);
    if (count <= 0) return best;
    const double sx = query.sum[a+count] - query.sum[a], sy = target.sum[b+count] - target.sum[b];
    const double vx = query.squared[a+count] - query.squared[a] - sx * sx / count;
    const double vy = target.squared[b+count] - target.squared[b] - sy * sy / count;
    float dot;
    vDSP_dotpr(query.samples.data()+a, 1, target.samples.data()+b, 1, &dot, count);
    if (vx > 1e-12 && vy > 1e-12)
        best.full = std::clamp((dot - sx * sy / count) / std::sqrt(vx * vy), -1.0, 1.0);
    best.coverage = double(count) / query_size;
    return best;
}

Signal warped(const Signal& source, double ratio) {
    const int length = int(source.samples.size() / ratio);
    std::vector<float> result(length);
    for (int i = 0; i < length; ++i) {
        const double at = i * ratio;
        const int index = int(at);
        const int next = std::min(index + 1, int(source.samples.size()) - 1);
        result[i] = source.samples[index] + float(at - index) * (source.samples[next] - source.samples[index]);
    }
    return prepare(std::move(result));
}

void speed_sweep(const std::vector<Clip>& itch, const std::vector<Clip>& steam) {
    std::vector<float> scratch;
    std::cout << "itch_key\tsteam_key\tsteam_playback_speed\torientation\twindow_r\tfull_r\tquery_overlap\tlonger_overlap\tlag_ms\n";
    std::cout << std::setprecision(6);
    for (const auto& b : steam) {
        for (int step = 0; step <= 20; ++step) {
            double speed = 0.75 + 0.025 * step;
            auto forward = warped(b.forward, speed);
            auto reverse = warped(b.reversed, speed);
            for (const auto& a : itch) {
                for (int direction = 0; direction < 2; ++direction) {
                    const Signal& transformed = direction ? reverse : forward;
                    const Signal& query = transformed.samples.size() <= a.forward.samples.size() ? transformed : a.forward;
                    const Signal& target = &query == &transformed ? a.forward : transformed;
                    auto result = compare(query, target, scratch);
                    const double long_coverage = result.coverage * query.samples.size() / target.samples.size();
                    if (std::abs(result.full) >= 0.55)
                        std::cout << a.key << '\t' << b.key << '\t' << speed << '\t'
                                  << (direction ? "reverse" : "forward") << '\t' << result.peak << '\t'
                                  << result.full << '\t' << result.coverage << '\t' << long_coverage
                                  << '\t' << 0.5 * result.offset << '\n';
                }
            }
        }
        std::cout.flush();
    }
}

int main(int argc, char **argv) {
    if (argc != 2 && argc != 3) return 2;
    std::ifstream manifest(argv[1]);
    std::string line;
    std::vector<Clip> itch, steam;
    while (std::getline(manifest, line)) {
        std::istringstream row(line);
        std::string build, key, path, hz, channels;
        std::getline(row, build, '\t');
        std::getline(row, key, '\t');
        std::getline(row, path, '\t');
        std::getline(row, hz, '\t');
        std::getline(row, channels, '\t');
        (build == "itch" ? itch : steam).push_back(load_clip(key, path, std::stoi(hz), std::stoi(channels)));
    }
    if (argc == 3 && std::string(argv[2]) == "speed") {
        speed_sweep(itch, steam);
        return 0;
    }
    std::vector<float> scratch;
    std::cout << "itch_key\tsteam_key\tquery_build\tforward_window_r\tforward_full_r\tforward_overlap\tforward_lag_ms\t"
                 "reverse_window_r\treverse_full_r\treverse_overlap\treverse_lag_ms\tquery_window_ms\n";
    std::cout << std::setprecision(6);
    for (const auto& a : itch) {
        for (const auto& b : steam) {
            bool itch_first = a.forward.samples.size() <= b.forward.samples.size();
            const Clip& query = itch_first ? a : b;
            const Clip& target = itch_first ? b : a;
            const Match forward = compare(query.forward, target.forward, scratch);
            const Match reverse = compare(query.reversed, target.forward, scratch);
            std::cout << a.key << '\t' << b.key << '\t' << (itch_first ? "itch" : "steam") << '\t'
                      << forward.peak << '\t' << forward.full << '\t' << forward.coverage << '\t'
                      << 0.5 * forward.offset << '\t' << reverse.peak << '\t' << reverse.full << '\t'
                      << reverse.coverage << '\t' << 0.5 * reverse.offset << '\t' << 0.5 * forward.window << '\n';
        }
        std::cout.flush();
    }
}
