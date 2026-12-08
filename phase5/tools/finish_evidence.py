"""Resolve moved gameplay fields and show why seven identical streams have different banks."""
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys

from integrity import write_json, write_tsv

workspace, depot, phase = (Path(v).resolve() for v in sys.argv[1:])
out = phase / "evidence"

def rows(p):
    with p.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

status = rows(out / "priority-28-audio-comparison.tsv")
refs = rows(out / "gameplay-reference-comparison.tsv")
shift = {(r["october_clip"], r["file"], r["october_component"], r["october_pointer"]): r
         for r in rows(out / "shifted-gameplay-fields.tsv")}
priority = {r["october_name"]: r for r in status}
resolved = []
validated = {(r["clip"], r["file"], r["object_pathid"], r["pointer_offset"])
             for r in rows(out / "december-priority-pointer-candidates.tsv")
             if r["status"] == "game script serialized field candidate"}
for ref in refs:
    move = shift.get((ref["october_clip"], ref["component_file"], ref["october_component"], ref["october_pointer"]))
    comparison = priority[ref["october_clip"]]
    name = move["december_clip"] if move else ref["december_clip"]
    pointer = move["december_pointer"] if move else ref["december_field_offset"]
    assert name == comparison["december_name"]
    assert (name, ref["component_file"], ref["december_component"], pointer) in validated
    resolved.append([ref["october_clip"], name, comparison["classification"], ref["component_file"],
                     ref["script"], ref["owner_hierarchy"], ref["october_component"], ref["october_pointer"],
                     ref["field_offset"], ref["december_component"], pointer,
                     move["december_relative_offset"] if move else ref["field_offset"],
                     move["role"] if move else "matched component and field offset"])
assert len(resolved) == len(validated) == 53
write_tsv(out / "gameplay-reference-resolved.tsv",
          ("october_clip december_clip classification file script owner_hierarchy october_component october_pointer "
           "october_relative_offset december_component december_pointer december_relative_offset basis").split(), resolved)

def load_bank(directory, row):
    with (directory / row["resource_path"]).open("rb") as stream:
        stream.seek(int(row["resource_offset"],16))
        data = stream.read(int(row["bank_bytes"]))
    assert hashlib.sha256(data).hexdigest() == row["bank_sha256"]
    header_bytes, name_bytes = struct.unpack_from("<II", data, 12)
    return data, 60+header_bytes+name_bytes

a = {r["key"]:r for r in rows(workspace / "phase3/evidence/steam-all-audio.tsv")}
b = {r["key"]:r for r in rows(out / "december-all-audio.tsv")}
differences = []
for r in status:
    if r["classification"] != "Renamed with identical audio":
        continue
    earlier, start_a = load_bank(workspace / "steam-october-original", a[r["october_key"]])
    later, start_b = load_bank(depot, b[r["december_key"]])
    changed_header_offsets = (
        ",".join(hex(i) for i,(x,y) in enumerate(zip(earlier[:start_a], later[:start_b])) if x != y)
        if start_a == start_b else "")
    differences.append([r["october_name"], r["december_name"], len(earlier), len(later), start_a, start_b,
                        changed_header_offsets, earlier[start_a:] == later[start_b:]])
write_tsv(out / "identical-audio-bank-differences.tsv",
          ("october_clip december_clip october_bank_bytes december_bank_bytes october_region_start "
           "december_region_start different_header_offsets full_padded_audio_region_identical").split(), differences)

old_meta = json.loads((workspace / "evidence/il2cpp-layout.json").read_text())
new_meta = json.loads((phase / "work/december-metadata/il2cpp-layout.json").read_text())
identity = {}
for label, root, index, meta in (("october", workspace / "steam-october-original", workspace / "evidence", old_meta),
                                   ("december", depot, phase / "work/december-assets", new_meta)):
    data = root/"DEEPWARD_Demo_Data"
    windows = root/"GameAssembly.dll"
    with windows.open("rb") as stream:
        pe = struct.unpack("<I", stream.read(64)[60:64])[0]
        stream.seek(pe)
        nt = stream.read(264)
    signature, machine = struct.unpack_from("<4sH", nt)
    assert signature == b"PE\0\0" and machine == 0x8664
    clr = struct.unpack_from("<II", nt, 24+112+14*8)
    assert clr == (0,0)
    with (data/"globalgamemanagers").open("rb") as stream:
        version = stream.read(80)[48:].split(bytes(1))[0].decode()
    boot = dict(line.split("=",1) for line in (data/"boot.config").read_text().splitlines() if "=" in line)
    containers = json.loads((index/"asset-containers.json").read_text())
    identity[label] = {"unity_player_version": version, "unity_serialized_versions": {
        row["file"]: row["Unity"] for row in containers}, "platform": "Windows x64", "scripting": "IL2CPP",
        "gameassembly_clr_directory_rva_and_size": clr, "metadata_version": meta["version"],
        "managed_assembly_csharp_files": len(list(data.rglob("Assembly-CSharp.dll"))),
        "boot_config": boot}
write_json(out/"engine-build-comparison.json", identity)
