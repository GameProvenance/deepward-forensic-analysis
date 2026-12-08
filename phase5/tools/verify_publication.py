"""Check Phase 5 publication evidence using only repository text files."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys

def tsv(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

def digest(path):
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()

def sha_list(path):
    return {name.removeprefix("./"): sha for sha, name in (
        line.split("  ", 1) for line in path.read_text().splitlines())}

def index(rows, key):
    keyed = {r[key]: r for r in rows}
    assert len(keyed) == len(rows), f"Duplicate value in {key}"
    return keyed

def verify(root):
    phase = root / "phase5"
    out = phase / "evidence"
    lineage = tsv(phase / "source-artifact-lineage.tsv")
    targets = set()
    for row in lineage:
        label = row["publication_path"]
        path = PurePosixPath(label)
        assert path.parts[0] == "phase5" and ".." not in path.parts and label not in targets
        targets.add(label)
        public_sha = digest(root / path)
        assert public_sha == row["publication_sha256"], label
        if row["transformation"] == "byte-preserved":
            assert public_sha == row["review_sha256"], label
    sources = json.loads((phase / "reviewed-archive.json").read_text())
    assert sources["member_count_excluding_checksum_list"] == 93

    before = {"october": sha_list(root / "evidence/sha256-before.txt"),
              "december": sha_list(out / "december-sha256-before.txt")}
    october_check = index(tsv(out / "october-original-baseline-check.tsv"), "path")
    assert set(october_check) == set(before["october"])
    for path, digest_hex in before["october"].items():
        row = october_check[path]
        assert row["original_sha256"] == row["observed_sha256"] == digest_hex and row["status"] == "OK"
    changes = index(tsv(out / "file-change-inventory.tsv"), "path")
    assert len(changes) == 97
    assert Counter(r["status"] for r in changes.values() if r["october_kind"] == "file") == {
        "unchanged": 46, "changed": 36}
    for build in before:
        after = index(tsv(out / f"{build}-after-check.tsv"), "path")
        assert set(after) == set(changes)
        assert Counter(r["kind"] for r in after.values()) == {"file": 82, "directory": 15}
        assert set(before[build]) == {path for path, r in after.items() if r["kind"] == "file"}
        for path, row in after.items():
            assert row["status"] == "OK"
            assert row["before_sha256"] == row["after_sha256"] == before[build].get(path, "")
            assert changes[path][f"{build}_sha256"] == row["after_sha256"]
            assert changes[path][f"{build}_kind"] == row["kind"]
            assert changes[path][f"{build}_bytes"] == row["bytes"]
    dec_manifest = index(tsv(out / "december-manifest-verification.tsv"), "path")
    assert set(dec_manifest) == set(changes)
    for path, row in dec_manifest.items():
        assert row["status"] == "OK"
        for field in ("kind", "bytes", "sha1"):
            assert row[f"manifest_{field}"] == row[f"observed_{field}"]
        assert row["observed_sha256"] == before["december"].get(path, "")

    older = index(tsv(root / "phase3/evidence/steam-all-audio.tsv"), "key")
    newer = index(tsv(out / "december-all-audio.tsv"), "key")
    labels = index(tsv(root / "phase2/evidence/labelled-audioclips.tsv"), "unity_name")
    priority = index(tsv(out / "priority-28-audio-comparison.tsv"), "october_name")
    assert (len(older), len(newer), len(labels), len(priority)) == (442, 355, 28, 28)
    assert set(labels) == set(priority)
    assert not set(labels) & {r["unity_name"] for r in newer.values()}
    assert Counter(r["classification"] for r in priority.values()) == {
        "Renamed with identical audio": 7, "Re-encoded or modified": 4, "Replaced": 17}
    pcm_fields = ("pcm_s16le_sha256", "rate", "channels", "pcm_frames")
    enc_fields = ("encoded_frames_sha256", "codec_id", "vorbis_setup_id", "rate", "channels", "fsb_frames")
    exact = {}
    for name, row in priority.items():
        a = older[row["october_key"]]
        b = newer[row["december_key"]]
        assert a["unity_name"] == name and b["unity_name"] == row["december_name"]
        assert labels[name]["bank_sha256"] == a["bank_sha256"]
        for tag, record in (("october", a), ("december", b)):
            for field in ("bank_sha256", "encoded_frames_sha256", "pcm_s16le_sha256"):
                public_field = field.replace("pcm_s16le_sha256", "pcm_sha256")
                assert row[f"{tag}_{public_field}"] == record[field]
        pcm_match = all(a[f] == b[f] for f in pcm_fields)
        assert pcm_match == (row["same_pcm"] == "True")
        if pcm_match:
            assert row["classification"] == "Renamed with identical audio"
            assert all(a[f] == b[f] for f in enc_fields)
            assert a["bank_sha256"] != b["bank_sha256"]
            exact[name] = row["december_name"]
        elif row["classification"] == "Re-encoded or modified":
            assert abs(float(row["aligned_waveform_r"])) >= .90
            assert float(row["longer_clip_coverage"]) >= .80
    banks = index(tsv(out / "identical-audio-bank-differences.tsv"), "october_clip")
    assert {name: row["december_clip"] for name, row in banks.items()} == exact and len(exact) == 7
    assert all(row["full_padded_audio_region_identical"] == "True" for row in banks.values())

    selected_pairs = {(r["october_key"],r["december_key"]): r for r in priority.values()}
    pairs = set()
    checked = 0
    with (out / "audio-waveform-pairs.tsv").open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            pair = row["october_key"], row["december_key"]
            assert pair[0] in older and pair[1] in newer and pair not in pairs
            pairs.add(pair)
            if pair in selected_pairs:
                target = selected_pairs[pair]
                direction = target["orientation"]
                assert abs(float(target["aligned_waveform_r"]) - float(row[f"{direction}_full_r"])) <= 0.000001
                lengths = sorted(int(clip["pcm_frames"])*2000//int(clip["rate"])
                                 for clip in (older[pair[0]], newer[pair[1]]))
                overlap = float(row[f"{direction}_overlap"])*lengths[0]/lengths[1]
                assert abs(float(target["longer_clip_coverage"]) - overlap) <= 0.000001
                checked += 1
    assert checked == 28 and len(pairs) == len(older)*len(newer) == 156910
    speed = tsv(out / "priority-audio-speed-candidates.tsv")
    priority_keys = {key for key, _ in selected_pairs}
    assert all(r["october_key"] in priority_keys and r["december_key"] in newer and
               .75 <= float(r["december_playback_speed"]) <= 1.25 and abs(float(r["full_r"])) >= .55
               for r in speed)

    previous = {(r["clip"], Path(r["serialized_file"]).name, r["object_path_id"], r["pointer_offset"])
                for r in tsv(root / "evidence/tagged-audio-references.tsv")}
    december_refs = {(r["clip"], r["file"], r["object_pathid"], r["pointer_offset"])
                     for r in tsv(out / "december-priority-pointer-candidates.tsv")}
    refs = tsv(out / "gameplay-reference-resolved.tsv")
    assert len(refs) == len(december_refs) == 53
    assert len({(r["file"], r["october_component"]) for r in refs}) == 18
    assert sum(r["october_relative_offset"] != r["december_relative_offset"] for r in refs) == 4
    for r in refs:
        p = priority[r["october_clip"]]
        assert r["december_clip"] == p["december_name"] and r["classification"] == p["classification"]
        assert (r["october_clip"], r["file"], r["october_component"], r["october_pointer"]) in previous
    assert {(r["december_clip"], r["file"], r["december_component"], r["december_pointer"])
            for r in refs} == december_refs
    print(f"Phase 5 verified. {len(targets)} artifact-lineage rows, 164 matching depot file rereads, "
          "28 clip rows, seven exact audio matches, 156,910 waveform pairs and 53 gameplay references.")

if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
