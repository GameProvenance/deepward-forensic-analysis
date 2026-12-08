"""Join both builds by name, bank, packet and PCM, then account for the 28 labels."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

from integrity import write_json, write_tsv

workspace = Path(sys.argv[1]).resolve()
phase = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else workspace / "phase5"
out = phase / "evidence"
work = phase / "work"

def read(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

old = {r["key"]: r for r in read(workspace / "phase3/evidence/steam-all-audio.tsv")}
new = {r["key"]: r for r in read(out / "december-all-audio.tsv")}
labels = {f"{Path(r['serialized_file']).name}:{r['path_id']}": r for r in
          read(workspace / "phase2/evidence/labelled-audioclips.tsv")}
assert len(labels) == 28
enc_fields = ("codec_id", "vorbis_setup_id", "rate", "channels", "fsb_frames", "encoded_frames_sha256")
pcm_fields = ("rate", "channels", "pcm_frames", "pcm_s16le_sha256")
def equal_flags(a, b):
    return {
        "same_name": a["unity_name"] == b["unity_name"],
        "same_bank": a["bank_sha256"] == b["bank_sha256"],
        "same_encoded_frames": all(a[k] == b[k] for k in enc_fields),
        "same_pcm": bool(a["pcm_s16le_sha256"]) and all(a[k] == b[k] for k in pcm_fields),
    }

references = defaultdict(list)
layout = read(out / "gameplay-component-audio-layout.tsv")
shifted_offsets = {("10303", "92"): (104, "SlowTimeGadget deactivation cue"),
                   ("10790", "136"): (176, "WeaponMelee impact cue"),
                   ("10791", "148"): (188, "WeaponMelee impact cue"),
                   ("11127", "88"): (100, "StompGadget battle cry")}
shifted = []
for r in read(out / "gameplay-reference-comparison.tsv"):
    moved = shifted_offsets.get((r["october_component"], r["field_offset"]))
    if moved:
        offset, field = moved
        slot = next(v for v in layout if v["october_component"] == r["october_component"] and
                    v["file"] == r["component_file"] and int(v["relative_offset"]) == offset)
        new_key = slot["december_clip_key"]
        assert new_key in new
        shifted.append([r["october_clip"], r["component_file"], r["october_component"], r["october_pointer"],
                        r["field_offset"], r["december_component"], hex(int(r["december_object_offset"], 16)+offset),
                        offset, slot["december_clip"], new_key, field])
        references[r["october_clip_key"]].append(new_key)
    elif r["december_clip_key"]:
        references[r["october_clip_key"]].append(r["december_clip_key"])
write_tsv(out / "shifted-gameplay-fields.tsv",
          ("october_clip file october_component october_pointer october_relative_offset december_component "
           "december_pointer december_relative_offset december_clip december_key role").split(), shifted)

comparisons = read(work / "all-waveform-pairs.tsv")
assert len(comparisons) == len(old)*len(new)
assert len({(r["itch_key"], r["steam_key"]) for r in comparisons}) == len(comparisons)
pair_links = []
by_old = defaultdict(list)
by_new = defaultdict(list)
waves = {}
counts = defaultdict(lambda: [set(), set(), 0])
controls = []
for r in comparisons:
    ak, bk = r["itch_key"], r["steam_key"]
    a, b = old[ak], new[bk]
    flags = equal_flags(a, b)
    if any(flags.values()):
        pair_links.append([ak, bk, a["unity_name"], b["unity_name"], *flags.values()])
    for key, hit in flags.items():
        if hit:
            counts[key][0].add(ak)
            counts[key][1].add(bk)
            counts[key][2] += 1
    if flags["same_pcm"]:
        controls.append(float(r["forward_full_r"]))
    choices = []
    for direction in ("forward", "reverse"):
        full_r = float(r[f"{direction}_full_r"])
        overlap = float(r[f"{direction}_overlap"])
        a_frames = int(a["pcm_frames"])*2000//int(a["rate"])
        b_frames = int(b["pcm_frames"])*2000//int(b["rate"])
        longer = overlap * min(a_frames,b_frames)/max(a_frames,b_frames)
        choices.append((full_r, longer, direction, r[f"{direction}_lag_ms"]))
    best = max(choices, key=lambda c: (abs(c[0]), c[1]))
    waves[ak,bk] = best
    selection = abs(best[0])*best[1]**0.5
    entry = (selection, best, ak, bk, flags)
    by_old[ak].append(entry)
    by_new[bk].append(entry)
assert controls and min(controls) >= 0.99999
headings = ["october_key", "december_key", "october_name", "december_name", *equal_flags(next(iter(old.values())),next(iter(new.values())))]
write_tsv(out / "audio-exact-and-name-pairs.tsv", headings, pair_links)

# Keep the complete numerical screen, normalizing the library's old build labels.
wave_header = list(comparisons[0])
wave_header[:2] = ["october_key", "december_key"]
write_tsv(out / "audio-waveform-pairs.tsv", wave_header,
          ([*list(r.values())[:2], {"itch":"october","steam":"december"}[r["query_build"]],
            *list(r.values())[3:]] for r in comparisons))
speed = read(work / "priority-speed-pairs.tsv")
speed_header = list(speed[0])
speed_header[:3] = ["october_key", "december_key", "december_playback_speed"]
write_tsv(out / "priority-audio-speed-candidates.tsv", speed_header, (r.values() for r in speed))

def fields(entry):
    _, (corr, overlap, direction, lag), ak, bk, flags = entry
    return [ak, bk, old[ak]["unity_name"], new[bk]["unity_name"], *flags.values(),
            f"{corr:.6f}", f"{overlap:.6f}", direction, lag]
screen_fields = ["waveform_r", "longer_clip_coverage", "direction", "lag_ms"]
rows = []
for side, matches in (("october", by_old), ("december", by_new)):
    for entries in matches.values():
        def order(row):
            flags = row[-1]
            return (flags["same_bank"], flags["same_encoded_frames"], flags["same_pcm"],
                    flags["same_name"], row[0])
        best = max(entries, key=order)
        flags = best[-1]
        summary = next((label for flag, label in (
            ("same_bank", "identical FSB bank"), ("same_encoded_frames", "identical encoded frames"),
            ("same_pcm", "identical PCM"), ("same_name", "same label, different audio bytes"))
                        if flags[flag]), "waveform candidate only")
        rows.append([side, summary, *fields(best)])
write_tsv(out / "all-audio-per-record-comparison.tsv",
          ["record_side", "strongest_join", *headings, *screen_fields], rows)

priority = []
for ak, label in labels.items():
    a = old[ak]
    exact = [bk for bk in new if equal_flags(a, new[bk])["same_pcm"]]
    targets = sorted(set(references[ak]))
    strongest = max(by_old[ak], key=lambda row: row[0])
    if exact:
        bk, = exact
        classification = "Unchanged" if label["unity_name"] == new[bk]["unity_name"] else "Renamed with identical audio"
        note = "Same canonical PCM and stream format"
        assert bk in targets
    elif len(targets) == 1:
        bk, = targets
        r, overlap, _, _ = waves[ak,bk]
        if abs(r) >= .90 and overlap >= .80:
            classification, note = "Re-encoded or modified", "Same gameplay role and strong whole-clip waveform alignment; PCM differs"
        elif abs(r) < .60 and strongest[0] < .60:
            classification, note = "Replaced", "Different audio in the matched gameplay role; no strong depot-wide waveform match"
        else:
            classification, note = "Unresolved", "Waveform or reference evidence is inconclusive"
    else:
        bk = ""
        classification, note = "Unresolved", "No unique December gameplay target"
    b = new.get(bk)
    assert b is not None
    flags = equal_flags(a,b)
    r, coverage, direction, lag = waves[ak,bk]
    speed_matches = [s for s in speed if s["itch_key"] == ak and float(s["longer_overlap"]) >= .65]
    best_speed = max(speed_matches, key=lambda s: abs(float(s["full_r"])), default={})
    priority.append([a["unity_name"], classification, b["unity_name"], ak, bk,
                     a["bank_sha256"], b["bank_sha256"], a["encoded_frames_sha256"], b["encoded_frames_sha256"],
                     a["pcm_s16le_sha256"], b["pcm_s16le_sha256"], a["codec"], b["codec"], a["duration_s"],
                     b["duration_s"], *flags.values(), f"{r:.6f}", f"{coverage:.6f}", direction, lag,
                     new[strongest[3]]["unity_name"], f"{strongest[1][0]:.6f}", f"{strongest[1][1]:.6f}",
                     best_speed.get("full_r", ""), best_speed.get("longer_overlap", ""),
                     new[best_speed["steam_key"]]["unity_name"] if best_speed else "", len(references[ak]), note])
write_tsv(out / "priority-28-audio-comparison.tsv",
          ("october_name classification december_name october_key december_key october_bank_sha256 "
           "december_bank_sha256 october_encoded_frames_sha256 december_encoded_frames_sha256 october_pcm_sha256 "
           "december_pcm_sha256 october_codec december_codec october_duration_s december_duration_s same_name "
           "same_bank same_encoded_frames same_pcm aligned_waveform_r longer_clip_coverage orientation lag_ms "
           "strongest_depot_candidate strongest_waveform_r strongest_longer_coverage best_speed_r "
           "best_speed_longer_coverage best_speed_candidate gameplay_field_count basis").split(), priority)

write_json(out / "audio-comparison-summary.json", {
    "october_records": len(old), "december_records": len(new), "waveform_pairs": len(comparisons),
    "waveform_pcm_pair_controls": {"pairs": len(controls), "minimum_forward_r": min(controls)},
    "joins": {k: dict(zip(("october_records", "december_records", "pairs"), (len(a), len(b), c)))
              for k, (a,b,c) in counts.items()},
    "best_join_by_side": {side: dict(Counter(row[1] for row in rows if row[0] == side))
                          for side in ("october", "december")},
    "priority_speed_pairs": len(labels)*len(new),
    "priority_classification_counts": dict(Counter(row[1] for row in priority)),
})
