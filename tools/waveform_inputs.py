"""Create waveform tool manifests from two private decode_audio.py tables."""
import csv
from pathlib import Path
import sys


def main(phase):
    work = phase / "work"
    with (work / "waveform-input.tsv").open("x") as full, (work / "speed-sweep-input.tsv").open("x") as speed:
        for build in ("itch", "steam"):
            with (phase / "evidence" / f"{build}-all-audio.tsv").open(newline="") as stream:
                for row in csv.DictReader(stream, delimiter="\t"):
                    if row["decode_error"]:
                        raise ValueError(f"Audio decode failed for {build} {row['key']}")
                    data = (work / f"pcm-{build}" / row["local_pcm_name"]).resolve(strict=True)
                    fields = [build, row["key"], str(data), row["rate"], row["channels"]]
                    if any("\n" in field or "\t" in field for field in fields):
                        raise ValueError("Manifest fields must not contain tabs or newlines")
                    line = "\t".join(fields) + "\n"
                    full.write(line)
                    if build == "itch" or row["name_provenance_candidate"]:
                        speed.write(line)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
