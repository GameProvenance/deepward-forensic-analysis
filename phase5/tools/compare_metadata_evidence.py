"""Compare provenance candidates, gameplay anchor sets and selected native audio calls."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

from integrity import write_json, write_tsv

workspace, depot, phase = (Path(v).resolve() for v in sys.argv[1:])
out = phase / "evidence"
prior = workspace / "phase2/evidence"
route = phase / "work/route-run/output/evidence"

def tsv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

def jsonlines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]

def contextualize(build, root, index):
    source = workspace / "tools/verify_evidence.py"
    text, sep, _ = source.read_text().partition("\ndef fsb_headers():")
    assert sep
    before = "root, out = map(Path, sys.argv[1:])"
    assert text.count(before) == 1
    text = text.replace(before, "root, out = input_root, input_index")
    local = {"input_root": root, "input_index": index}
    exec(compile(text, str(source), "exec"), local)
    return [[build, *r] for r in local["attribute_owners"]()]

attributes = contextualize("october", workspace / "steam-october-original", workspace / "evidence")
attributes.extend(contextualize("december", depot, phase / "work/december-metadata"))
write_tsv(out / "ai-assistant-attribute-comparison.tsv",
          ("build metadata_file text_offset text owner attribute_range blob_start blob_end token "
           "constructors matching_constructor_count ctor_index ctor_metadata_offset").split(), attributes)
markers = defaultdict(lambda: [[],[]])
for side, path in enumerate((workspace / "evidence/indicator-hits.jsonl", out / "december-indicator-hits.jsonl")):
    for file, offset, codec, term, context in jsonlines(path):
        markers[(file, codec, term.casefold())][side].append(offset)
rows = []
for (file, codec, term), (a,b) in sorted(markers.items()):
    conclusion = "manual review of exact term in raw scan"
    if term in ("eleven_labs", "elevenlabs", "elvenlabs"):
        conclusion = "October AudioClip provenance label removed"
    elif term == "unity.ai.assistant":
        conclusion = "Unity InternalsVisibleToAttribute entries; see attribute ownership table"
    elif term in ("c2pa", "gguf"):
        conclusion = "substring only; no corresponding valid provenance or model container established"
    elif term == ".cursor":
        conclusion = "Unity cursor symbols and API references"
    elif term == "generated with":
        conclusion = "Unity sprite-tiling diagnostic"
    elif term.endswith("attribute"):
        conclusion = "compiler/library code-generation attributes"
    rows.append([file, codec, term, len(a), len(b), ",".join(a), ",".join(b), conclusion])
write_tsv(out / "ai-provenance-marker-comparison.tsv",
          "file encoding term october_count december_count october_offsets december_offsets assessment".split(), rows)

refs = tsv(out / "gameplay-reference-comparison.tsv")
component_map = {(r["component_file"], int(r["october_component"])):
                 (r["component_file"], int(r["december_component"])) for r in refs if r["december_component"]}
reverse = {v:k for k,v in component_map.items()}
anchor_map = defaultdict(lambda: [Counter(),Counter()])
oct = json.loads((prior / "resource-settings-routes.json").read_text())
dec = json.loads((route / "resource-settings-routes.json").read_text())
for side, items in enumerate((oct,dec)):
    for entry in items:
        key = tuple(entry["component"])
        if side == 1:
            key = reverse[key]
        base = (*key, entry["script"], entry["owner"], entry["id"], entry["settings_path"]["prefab_path"])
        for kind, anchors in (("direct settings ID", entry["direct_scene_occurrences"]),
                              ("equipment indirection", entry["settings_indirection"])):
            for value in anchors:
                via = value.get("through_id", "")
                value = value.get("anchor", value)
                node = value["object"]
                if value["active"]:
                    anchor_map[base][side][(kind, via, node["file"], node["script"],
                                            node.get("owner",""))] += 1
rows = []
for base, (a,b) in sorted(anchor_map.items()):
    for anchor in sorted(a.keys() | b.keys()):
        rows.append([*base, component_map[base[:2]][1], *anchor, a[anchor], b[anchor]])
write_tsv(out / "gameplay-active-scene-route-comparison.tsv",
          ("file october_component script owner setting_id prefab_alias december_component route_kind "
           "intermediate_setting scene anchor_script anchor_owner october_count december_count").split(), rows)

filtered = {}
for tag, path in (("october", prior / "native-direct-calls.tsv"),
                  ("december", phase / "work/native-run/output/evidence/native-direct-calls.tsv")):
    calls = tsv(path)
    names = {"PlayClipAtPoint", "PlayOneShot", "SetClip", "set_clip", "Play", "PlayFootstepSound",
             "PlaySound", "PlayInjurySound", "PlayDeathSound", "PlayHitSound", "ReadyEffect",
             "get_Item", "get_clip", "RandomElement", "Range", "Load", "GetSettings", "LoadCategory_Internal",
             "SpawnEnemy", "GetOrCreateAgent", "CreateObject", "CreateGadget", "GetOrCreateGadget"}
    filtered[tag] = {(r["source_symbol"], symbol) for r in calls
                     for symbol in r["possible_target_symbols"].split(" | ")
                     if symbol.rsplit(".",1)[-1] in names and len(r["possible_target_symbols"]) < 2000}
    write_tsv(out/f"{tag}-native-audio-call-evidence.tsv",
              list(calls[0]), (r.values() for r in calls if len(r["possible_target_symbols"]) < 2000 and any(
                  (r["source_symbol"], symbol) in filtered[tag] for symbol in r["possible_target_symbols"].split(" | "))))
write_tsv(out / "native-audio-call-comparison.tsv",
          "routine candidate_callee october december".split(),
          ([*pair, pair in filtered["october"], pair in filtered["december"]]
           for pair in sorted(filtered["october"] | filtered["december"])))

write_json(out / "gameplay-route-and-marker-summary.json", {
    "settings_anchor_signatures": len(rows),
    "settings_anchor_signature_counts_unchanged": sum(r[-2] == r[-1] for r in rows),
    "settings_anchor_signature_counts_changed": sum(r[-2] != r[-1] for r in rows),
    "october_full_scan_terms": dict(Counter(r[3].casefold() for r in jsonlines(workspace / "evidence/indicator-hits.jsonl"))),
    "december_full_scan_terms": dict(Counter(r[3].casefold() for r in jsonlines(out / "december-indicator-hits.jsonl")))
})
