"""Join gameplay component IDs to typed settings records and Unity Resources keys."""
from collections import Counter, defaultdict
import csv
import json
import re
import struct

from reachability import (files, scenes, describe, component, obj_of, parents,
                          resource_keys, scene_status, out)

def aligned_strings(file, start, end, pattern):
    for match in pattern.finditer(file.content, start, end):
        pos = match.start()
        if pos >= start + 4 and pos % 4 == 0:
            count, = struct.unpack_from("<I", file.content, pos - 4)
            if count == len(match[0]) and match.end() + (-match.end() % 4) <= end:
                yield match[0].decode("ascii"), pos

ids = re.compile(rb"(?:Agent|Weapon|Gadget|Mission|Equipment)\.[A-Za-z0-9_]+")
paths = re.compile(rb"Prefabs/(?:Agents|Weapons|Gadgets)/[A-Za-z0-9_]+", re.I)
prefabs = {}
for node, aliases in resource_keys.items():
    if obj_of(node).classid == 1:
        for key, offset in aliases:
            if key.lower().startswith(("prefabs/agents/", "prefabs/weapons/", "prefabs/gadgets/")):
                prefabs[key.casefold()] = (node, offset)

settings = defaultdict(list)
scene_ids = defaultdict(list)
settings_references = defaultdict(list)
for name, file in files.items():
    if name not in scenes and name not in ("resources.assets", "globalgamemanagers.assets") and not name.startswith("sharedassets"):
        continue
    for ob in file.in_order:
        if ob.classid != 114:
            continue
        key = name, ob.pathid
        go, enabled, script, named, fields = component(key)
        if not script.startswith("Assembly-CSharp/"):
            continue
        if script.startswith("Assembly-CSharp/Game.Settings.") and not go:
            for path, offset in aligned_strings(file, fields, ob.offset + ob.size, paths):
                if path.casefold() in prefabs:
                    node, rm_offset = prefabs[path.casefold()]
                    settings[named].append({"id": named, "settings": describe(key), "prefab_path": path,
                                            "path_string_offset": hex(offset), "resource_manager_pointer_offset": rm_offset,
                                            "prefab": describe(node)})
            for item, offset in aligned_strings(file, fields, ob.offset + ob.size, ids):
                if item != named:
                    settings_references[item].append((key, named, offset))
        elif name in scenes:
            for item, offset in aligned_strings(file, fields, ob.offset + ob.size, ids):
                if script.rsplit(".", 1)[-1] in {
                    "SpawnZone", "EnemySpawnPoint", "AgentSpawnPoint", "PlayerSpawnPoint", "SpawnPoint",
                    "GameplayScene", "TutorialStep", "GameplayDirector", "GameMode", "HeroSelection",
                    "HeroSelectionView", "PlayerAgent", "AgentsSelectionView", "SquadSelectionView",
                    "GameplayObjective", "PickupGadget", "ItemSpawnPoint", "AIScriptCommandSpawn",
                }:
                    context = scene_status(key)
                    if context:
                        scene_ids[item].append({"object": describe(key), "id_string_offset": hex(offset),
                                                "active": context[0], "hierarchy": context[1]})
                else:
                    settings_references[item].append((key, named, offset))

settings_by_prefab = defaultdict(list)
for ident, records in settings.items():
    for record in records:
        prefab = record["prefab"]
        settings_by_prefab[prefab["file"], prefab["path_id"]].append((ident, record))

all_routes = []
with (out / "component-reachability.jsonl").open() as f:
    for line in f:
        entry = json.loads(line)
        key = entry["file"], entry.get("owner_pathid")
        for ident, setting in settings_by_prefab[key]:
            direct_scenes = scene_ids[ident]
            second_degree = []
            for linked_key, linked_id, link_offset in settings_references[ident]:
                if linked_id in settings and linked_id != ident:
                    for anchor in scene_ids[linked_id][:8]:
                        second_degree.append({"through_id": linked_id, "settings_reference_offset": hex(link_offset),
                                              "settings_referencing_object": describe(linked_key), "anchor": anchor})
                elif linked_key[0] in scenes:
                    direct_scenes = direct_scenes + [{"object": describe(linked_key), "id_string_offset": hex(link_offset),
                                                       "active": bool((scene_status(linked_key) or [False])[0]),
                                                       "note": "Other gameplay-scene script field"}]
            all_routes.append({"component": [entry["file"],entry["path_id"]], "script": entry["script"],
                               "owner": entry["owner"], "clips": sorted(set(entry["clips"])),
                               "id": ident, "settings_path": setting, "direct_scene_occurrences": direct_scenes,
                               "settings_indirection": second_degree,
                               "other_settings_id_references": [
                                   {"object": describe(linked_key), "offset": hex(link_offset), "settings_name": linked_id}
                                   for linked_key, linked_id, link_offset in settings_references[ident]
                                   if linked_key[0] not in scenes]})
with (out / "resource-settings-routes.json").open("w") as stream:
    json.dump(all_routes, stream, indent=2)
with (out / "scene-setting-occurrences.tsv").open("w", newline="") as stream:
    writer = csv.writer(stream, delimiter="\t")
    writer.writerow("setting_id scene component_path_id component_object_offset id_string_offset script object_name active_hierarchy".split())
    for ident, anchors in sorted(scene_ids.items()):
        for row in anchors:
            obj = row["object"]
            writer.writerow([ident, obj["file"], obj["path_id"], obj["object_offset"], row["id_string_offset"],
                             obj.get("script", ""), obj.get("owner", ""), row["active"]])
for row in all_routes:
    direct = Counter((r["object"]["file"], r["active"]) for r in row["direct_scene_occurrences"])
    indirect = Counter((r["through_id"], r["anchor"]["object"]["file"], r["anchor"]["active"])
                       for r in row["settings_indirection"])
    print(row["owner"], row["id"], dict(direct), dict(indirect),
          [r["settings_name"] or r["object"]["script"] for r in row["other_settings_id_references"]][:12])
