/* Decode a length-prefixed stream of Vorbis packets to interleaved s16le. */
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include <libavcodec/avcodec.h>
#include <libavutil/mem.h>
#include <libavutil/samplefmt.h>

static int read_u32(uint32_t *value) {
    unsigned char b[4];
    size_t count = fread(b, 1, 4, stdin);
    if (!count && feof(stdin)) return 0;
    if (count != 4) return -1;
    *value = (uint32_t)b[0] | (uint32_t)b[1] << 8 | (uint32_t)b[2] << 16 | (uint32_t)b[3] << 24;
    return 1;
}

static int emit_frames(AVCodecContext *context, AVFrame *frame, int channels) {
    int ret;
    while ((ret = avcodec_receive_frame(context, frame)) == 0) {
        if (frame->format != AV_SAMPLE_FMT_FLTP || frame->ch_layout.nb_channels != channels) return -1;
        for (int i = 0; i < frame->nb_samples; ++i) {
            for (int c = 0; c < channels; ++c) {
                float sample = ((float *)frame->extended_data[c])[i];
                long quantized = lrintf(sample * 32768.0f);
                int16_t value = quantized < -32768 ? -32768 : quantized > 32767 ? 32767 : (int16_t)quantized;
                unsigned char bytes[2] = {(unsigned char)value, (unsigned char)((uint16_t)value >> 8)};
                if (fwrite(bytes, 1, 2, stdout) != 2) return -1;
            }
        }
        av_frame_unref(frame);
    }
    return (ret == AVERROR(EAGAIN) || ret == AVERROR_EOF) ? 0 : -1;
}

int main(void) {
    uint32_t channels, size;
    if (read_u32(&channels) != 1 || channels < 1 || channels > 8 ||
        read_u32(&size) != 1 || size == 0 || size > 65536) return 2;
    const AVCodec *codec = avcodec_find_decoder(AV_CODEC_ID_VORBIS);
    AVCodecContext *context = avcodec_alloc_context3(codec);
    AVFrame *frame = av_frame_alloc();
    AVPacket *packet = av_packet_alloc();
    if (!context || !frame || !packet) return 2;
    int status = 2;
    context->extradata = av_mallocz(size + AV_INPUT_BUFFER_PADDING_SIZE);
    context->extradata_size = (int)size;
    if (!context->extradata || fread(context->extradata, 1, size, stdin) != size ||
        avcodec_open2(context, codec, NULL) < 0) goto done;
    int result;
    while ((result = read_u32(&size)) == 1) {
        if (!size || size > 65535 || av_new_packet(packet, (int)size) < 0) goto done;
        if (fread(packet->data, 1, size, stdin) != size) goto done;
        if (avcodec_send_packet(context, packet) < 0 || emit_frames(context, frame, (int)channels) < 0) goto done;
        av_packet_unref(packet);
    }
    if (result < 0 || avcodec_send_packet(context, NULL) < 0 ||
        emit_frames(context, frame, (int)channels) < 0) goto done;
    status = fflush(stdout) == 0 ? 0 : 2;
done:
    av_packet_free(&packet);
    av_frame_free(&frame);
    avcodec_free_context(&context);
    return status;
}
