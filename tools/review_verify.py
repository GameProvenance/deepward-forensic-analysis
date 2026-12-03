"""Verify the text-only GameProvenance review without access to game files."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path, PurePosixPath
import sys

HASHLIST = "SHA256SUMS.txt"
ALLOWED = {".md", ".tsv", ".txt", ".json", ".jsonl", ".sha256", ".py", ".c", ".cpp"}
GIT_FILES = {".gitignore", ".gitattributes"}


def fail(message):
    raise ValueError(message)


def read_tsv(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root):
    expected = {}
    for line in (root / HASHLIST).read_text().splitlines():
        value, relative = line.split("  ", 1)
        path = PurePosixPath(relative)
        if path.is_absolute() or ".." in path.parts or relative in expected or relative == HASHLIST:
            fail(f"Unsafe or duplicate checksum member: {relative}")
        expected[relative] = value
    present = set()
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if relative.parts[0] == ".git":
            continue
        if path.is_symlink():
            fail(f"Unexpected link: {relative}")
        if not path.is_file() or relative.as_posix() == HASHLIST:
            continue
        if path.suffix not in ALLOWED and relative.as_posix() not in GIT_FILES:
            fail(f"Unexpected file type: {relative}")
        payload = path.read_bytes()
        payload.decode("utf-8")
        if b"\0" in payload:
            fail(f"Unexpected binary content: {relative}")
        name = relative.as_posix()
        present.add(name)
        if hashlib.sha256(payload).hexdigest() != expected.get(name):
            fail(f"Missing or mismatched checksum: {name}")
    if present != set(expected):
        fail("Publication checksum list and inventory differ")

    for record in read_tsv(root / "review/source-artifact-lineage.tsv"):
        copy = root / record["public_relative_path"]
        if digest(copy) != record["public_sha256"]:
            fail(f"Lineage table hash mismatch: {copy.name}")
        if record["transformation"] == "byte-preserved" and record["public_sha256"] != record["original_sha256"]:
            fail(f"Source hash unexpectedly changes: {copy.name}")
    before = {}
    for row in (root / "evidence/sha256-before.txt").read_text().splitlines():
        sha, path = row.split("  ", 1)
        before[path.removeprefix("./")] = sha
    manifest = read_tsv(root / "phase2/evidence/manifest-entries.tsv")
    if Counter(row["kind"] for row in manifest) != {"file": 82, "directory": 15}:
        fail("Unexpected Steam manifest entry counts")
    if {r["manifest_path"]: r["verified_phase1_sha256"] for r in manifest if r["kind"] == "file"} != before:
        fail("Steam baseline and manifest verification table differ")
    for path in ("evidence/sha256-verification.txt", "phase2/evidence/sha256-after-phase2.txt",
                 "phase3/evidence/steam-integrity-phase3.txt"):
        statuses = (root / path).read_text().splitlines()
        if {line.removeprefix("./").removesuffix(": OK") for line in statuses} != set(before):
            fail(f"Steam reread differs from baseline inventory: {path}")

    extracted = {r["member"]: r["sha256"] for r in read_tsv(root / "phase3/evidence/itch-extracted-inventory.tsv")
                 if r["kind"] == "file"}
    checked = {r["relative_path"]: r["expected_sha256"] for r in read_tsv(root / "phase3/evidence/itch-extracted-sha256-check.tsv")
               if r["status"] == "OK"}
    if len(extracted) != 70 or extracted != checked:
        fail("Itch.io extracted inventory differs from its reread")
    itch_zip_sha = (root / "phase3/evidence/itch-archive-before.sha256").read_text().split()[0]
    if json.loads((root / "phase3/evidence/itch-extraction.json").read_text())["sha256"] != itch_zip_sha:
        fail("Itch.io archive checksum and extraction record differ")

    clips = read_tsv(root / "phase2/evidence/labelled-audioclips.tsv")
    routes = read_tsv(root / "phase2/evidence/clip-route-summary.tsv")
    if len(clips) != 28 or len(routes) != 28 or {r["unity_name"] for r in clips} != {r["clip"] for r in routes}:
        fail("Labelled clip and gameplay route coverage differs")
    if len({r["bank_sha256"] for r in clips}) != 28:
        fail("Expected 28 distinct shipped bank hashes")
    earlier = read_tsv(root / "phase3/evidence/itch-all-audio.tsv")
    later = read_tsv(root / "phase3/evidence/steam-all-audio.tsv")
    if (len(earlier), len(later)) != (406, 442):
        fail("Unexpected comparative audio scope")
    by_later = {r["key"]: r for r in later}
    names = {r["unity_name"] for r in clips}
    pairs = read_tsv(root / "phase3/evidence/audio-exact-and-same-name-pairs.tsv")
    if any(by_later[r["steam_key"]]["unity_name"] in names for r in pairs):
        fail("An earlier exact or same-name counterpart for a labelled effect was listed")
    print(f"Verified {len(expected)} publication files; 82 Steam and 70 itch.io file checks; "
          "28 bank-and-route rows; 848 comparative audio records.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
