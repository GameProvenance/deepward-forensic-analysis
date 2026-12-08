"""Find December priority clip pointer candidates depot-wide and measure dialogue audio churn."""
from collections import Counter
import csv
from pathlib import Path
import re
import struct
import sys

from integrity import write_json, write_tsv

workspace, depot, phase = (Path(v).resolve() for v in sys.argv[1:])
out = phase / "evidence"
source = workspace / "phase2/tools/reachability.py"

def tsv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

def load_helpers(root):
    original, separator, _ = source.read_text().partition('\nwith (phase.parent / "evidence"')
    assert separator
    before = "root, phase = map(Path, sys.argv[1:])"
    assert original.count(before) == 1
    original = original.replace(before, "root, phase = depot, target_phase")
    namespace = {"__file__": str(source), "depot": root, "target_phase": phase}
    exec(compile(original, str(source), "exec"), namespace)
    return namespace

a = tsv(workspace / "phase3/evidence/steam-all-audio.tsv")
b = tsv(out / "december-all-audio.tsv")
priority_rows = tsv(out / "priority-28-audio-comparison.tsv")
priority = {r["december_key"] for r in priority_rows}
scene = load_helpers(depot)
files = scene["files"]
matches = []
for clip in (row for row in b if row["key"] in priority):
    filename = Path(clip["object_path"]).name
    for name, container in files.items():
        indices = [i for i, p in enumerate(container.externals, 1) if Path(p).name == filename]
        if name == filename:
            indices.append(0)
        for file_id in indices:
            query = struct.pack("<iq", file_id, int(clip["path_id"]))
            cursor = container.content.find(query)
            while cursor != -1:
                obj = container.containing(cursor, 12)
                if not cursor % 4 and obj and obj.classid != 83:
                    key = name, obj.pathid
                    relative = cursor - obj.offset
                    script, owner = "", ""
                    status = "aligned byte candidate"
                    if obj.classid == 114:
                        go, _, script, named, start = scene["component"](key)
                        if go:
                            owner = "/".join(n for n,_ in scene["parents"](go))
                        else:
                            owner = named
                        if cursor >= start and script.startswith("Assembly-CSharp/"):
                            status = "game script serialized field candidate"
                    if obj.classid == 82 and relative == 28:
                        status = "AudioSource clip field"
                    matches.append([clip["unity_name"], clip["key"], name, obj.pathid, obj.classid, hex(obj.offset),
                                    hex(cursor), relative, script, owner, status])
                cursor = container.content.find(query, cursor+1)
write_tsv(out / "december-priority-pointer-candidates.tsv",
          "clip clip_key file object_pathid class_id object_offset pointer_offset relative_offset script owner status".split(),
          sorted(matches))

# Check for new contexts beyond the 18 old components.
paired = {(r["component_file"], r["december_component"]) for r in tsv(out / "gameplay-reference-comparison.tsv")}
valid = [r for r in matches if r[-1] in ("game script serialized field candidate", "AudioSource clip field")]
extra = [r for r in valid if (r[2],str(r[3])) not in paired]
write_tsv(out / "december-priority-extra-pointer-candidates.tsv",
          "clip clip_key file object_pathid class_id object_offset pointer_offset relative_offset script owner status".split(),
          sorted(extra))

# Numbered labels corroborate removed audio records, with a payload-first join.
chains = tsv(out / "audio-exact-and-name-pairs.tsv")
dec_keys = {r["october_key"] for r in chains if r["same_pcm"] == "True"}
oct_keys = {r["december_key"] for r in chains if r["same_pcm"] == "True"}
voices = re.compile(r"^\[\d{6}\]\s+")
oct_numbered = [r for r in a if voices.search(r["unity_name"])]
dec_numbered = [r for r in b if voices.search(r["unity_name"])]
dec_named = [r for r in b if r["unity_name"].startswith("Joseph_") and r["key"] not in oct_keys]
rows = [[build, r["unity_name"],r["key"],r["pcm_s16le_sha256"], r["key"] in keys]
        for build, clip_rows, keys in (("october", oct_numbered, dec_keys),
                                       ("december", dec_numbered + dec_named, oct_keys))
        for r in clip_rows]
write_tsv(out / "dialogue-audio-label-evidence.tsv", ["build","unity_name","key","pcm_sha256","cross_build_pcm_match"],rows)
write_json(out / "dialogue-and-pointer-summary.json", {
    "october_numbered_dialogue_clip_records": len(oct_numbered),
    "december_numbered_dialogue_clip_records": len(dec_numbered),
    "october_numbered_exact_pcm_matches": sum(r["key"] in dec_keys for r in oct_numbered),
    "new_named_joseph_clip_records": len(dec_named),
    "priority_aligned_pointer_candidates": len(matches),
    "priority_pointer_classification_counts": dict(Counter(r[-1] for r in matches)),
    "priority_pointer_candidates_outside_corresponding_components": len(extra),
})
