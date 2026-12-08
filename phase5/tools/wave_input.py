"""Verify retained October PCM and prepare inputs for the Phase 3 waveform tool."""
import csv
import hashlib
from pathlib import Path
import sys

workspace = Path(sys.argv[1]).resolve()
phase = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else workspace / "phase5"
def read(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

october = read(workspace / "phase3/evidence/steam-all-audio.tsv")
december = read(phase / "evidence/december-all-audio.tsv")
labels = read(workspace / "phase2/evidence/labelled-audioclips.tsv")
priority = {f"{Path(row['serialized_file']).name}:{row['path_id']}": row for row in labels}
assert len(priority) == 28
with (phase / "work/waveform-input.tsv").open("w") as all_rows, (
        phase / "work/priority-speed-input.tsv").open("w") as subset:
    for entries, folder, side in ((october, workspace / "phase3/work/pcm-steam", "itch"),
                                  (december, phase / "work/pcm-december", "steam")):
        unique = set()
        for row in entries:
            key = row["key"]
            assert key not in unique
            unique.add(key)
            if key in priority and side == "itch":
                assert row["bank_sha256"] == priority[key]["bank_sha256"]
                assert row["pcm_s16le_sha256"] == priority[key]["decoded_pcm_sha256"]
            assert not row["decode_error"]
            local = folder / row["local_pcm_name"]
            assert hashlib.file_digest(open(local, "rb"), "sha256").hexdigest() == row["pcm_s16le_sha256"]
            line = "\t".join((side, key, str(local), row["rate"], row["channels"])) + "\n"
            all_rows.write(line)
            if side == "steam" or key in priority:
                subset.write(line)
