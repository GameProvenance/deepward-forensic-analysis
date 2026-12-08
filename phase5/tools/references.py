"""Pair previously documented gameplay components across the two depots."""
from collections import defaultdict
import csv
import json
from pathlib import Path
import struct
import sys

from integrity import write_tsv

workspace, december, phase = (Path(v).resolve() for v in sys.argv[1:])
out = phase / "evidence"
source = workspace / "phase2/tools/reachability.py"
prior = workspace / "phase2/evidence"
old_root = workspace / "steam-october-original"

def tsv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

def load_helpers(root):
    original, separator, _ = source.read_text().partition('\nwith (phase.parent / "evidence"')
    assert separator
    assert original.count("root, phase = map(Path, sys.argv[1:])") == 1
    original = original.replace("root, phase = map(Path, sys.argv[1:])", "root, phase = depot, target_phase")
    namespace = {"__file__": str(source), "depot": root, "target_phase": phase}
    exec(compile(original, str(source), "exec"), namespace)
    return namespace

def describe(build, key):
    go, enabled, script, named, start = build["component"](key)
    assert go
    hierarchy = build["parents"](go)
    obj = build["obj_of"](key)
    return (tuple(name for name, _ in hierarchy), script, named), obj, start, enabled, hierarchy

def audio_slots(build, key, index):
    _, obj, start, _, _ = describe(build, key)
    data = build["files"][key[0]].content
    slots = {}
    for offset in range(start, obj.offset + obj.size - 11, 4):
        ref = build["target"](key[0], struct.unpack_from("<iq", data, offset))
        if ref in index:
            slots[offset - obj.offset] = index[ref]
    return slots

def clip_index(rows):
    return {(Path(r["object_path"]).name, int(r["path_id"])): r for r in rows}

old = load_helpers(old_root)
new = load_helpers(december)
old_audio = clip_index(tsv(workspace / "phase3/evidence/steam-all-audio.tsv"))
new_audio = clip_index(tsv(out / "december-all-audio.tsv"))
accepted = tsv(prior / "clip-reachability.tsv")
old_refs = defaultdict(list)
for row in accepted:
    old_refs[(row["component_file"], int(row["component_pathid"]))].append(row)
signatures = {key: describe(old, key)[0] for key in old_refs}
prefixes = {(key[0], sig[0][-1], sig[1], sig[2]) for key, sig in signatures.items()}
destinations = defaultdict(list)
for name in {key[0] for key in old_refs}:
    for obj in new["files"][name].in_order:
        if obj.classid != 114:
            continue
        key = name, obj.pathid
        go, _, script, named, _ = new["component"](key)
        if go and (name, new["gameobject"](go)[0], script, named) in prefixes:
            destinations[(name, describe(new, key)[0])].append(key)

comparison, slot_details, route_inputs = [], [], set()
for key, refs in sorted(old_refs.items()):
    signature = signatures[key]
    hierarchy, script, _ = signature
    _, old_obj, _, old_enabled, old_active = describe(old, key)
    old_slots = audio_slots(old, key, old_audio)
    candidates = destinations[(key[0], signature)]
    candidate = candidates[0] if len(candidates) == 1 else None
    new_slots = {}
    if candidate:
        _, obj, _, enabled, active = describe(new, candidate)
        new_slots = audio_slots(new, candidate, new_audio)
        for relative, clip in new_slots.items():
            route_inputs.add((clip["unity_name"], str(new["files"][candidate[0]].path.relative_to(december)),
                              hex(obj.offset + relative), candidate[1], hex(obj.offset), 114,
                              script.replace("/", ".") + " name=" + signature[2], relative))
    for relative in sorted(old_slots.keys() | new_slots.keys()):
        a, b = old_slots.get(relative, {}), new_slots.get(relative, {})
        slot_details.append([key[0], key[1], candidate[1] if candidate else "", script,
                             "/".join(hierarchy), old_obj.size, obj.size if candidate else "",
                             relative, a.get("unity_name", ""), a.get("key", ""),
                             b.get("unity_name", ""), b.get("key", "")])
    for ref in refs:
        pointer = int(ref["clip_pointer"], 16)
        relative = pointer - old_obj.offset
        a, b = old_slots[relative], new_slots.get(relative, {})
        assert a["unity_name"] == ref["clip"]
        if not candidate:
            status = "no unique matching component"
        elif b:
            pcm_fields = ("rate", "channels", "pcm_frames", "pcm_s16le_sha256")
            status = "identical PCM" if all(a[k] == b[k] for k in pcm_fields) else "different audio target"
        elif relative + 12 <= obj.size and new["files"][candidate[0]].content[
                obj.offset + relative:obj.offset + relative + 12] == bytes(12):
            status = "null pointer at old field offset"
        else:
            status = "no AudioClip at old field offset"
        comparison.append([a["unity_name"], a["key"], status, key[0], script, "/".join(hierarchy),
                           key[1], hex(old_obj.offset), old_obj.size, hex(pointer), relative,
                           candidate[1] if candidate else "", hex(obj.offset) if candidate else "",
                           obj.size if candidate else "",
                           hex(obj.offset + relative) if candidate and relative + 12 <= obj.size else "",
                           b.get("unity_name", ""), b.get("key", ""), len(candidates),
                           old_enabled, enabled if candidate else "",
                           all(v for _, v in old_active), all(v for _, v in active) if candidate else ""])
write_tsv(out / "gameplay-reference-comparison.tsv",
          ("october_clip october_clip_key state component_file script owner_hierarchy october_component "
           "october_object_offset october_object_bytes october_pointer field_offset december_component "
           "december_object_offset december_object_bytes december_field_offset december_clip december_clip_key "
           "matching_component_count october_enabled december_enabled october_active_hierarchy "
           "december_active_hierarchy").split(), comparison)
write_tsv(out / "gameplay-component-audio-layout.tsv",
          ("file october_component december_component script owner_hierarchy october_object_bytes "
           "december_object_bytes relative_offset october_clip october_clip_key december_clip december_clip_key").split(),
          slot_details)
route_dir = phase / "work/route-run"
(route_dir / "evidence").mkdir(parents=True, exist_ok=True)
(route_dir / "output/evidence").mkdir(parents=True, exist_ok=True)
write_tsv(route_dir / "evidence/tagged-audio-references.tsv",
          "clip serialized_file pointer_offset object_path_id object_offset class_id record_detail field_offset".split(),
          sorted(route_inputs))
for label, build in (("october", old), ("december", new)):
    write_tsv(out / f"{label}-scene-list.tsv", ["serialized_file", "scene_path", "scene_string_offset"],
              ([name, *row] for name, row in build["scenes"].items()))
print(json.dumps({"october_references": len(comparison), "october_components": len(old_refs),
                  "december_matched_components": sum(len(v) == 1 for v in destinations.values()),
                  "december_candidate_audio_fields": len(route_inputs)}, indent=2))
