"""Choose one auditable active-scene route per labelled clip."""
import csv
import json
from pathlib import Path
import sys

phase = Path(sys.argv[1])
out = phase / "evidence"
routes = json.loads((out / "resource-settings-routes.json").read_text())
with (out / "labelled-audioclips.tsv").open() as f:
    labels = list(csv.DictReader(f, delimiter="\t"))
with (out / "component-reachability.jsonl").open() as f:
    owners = {(row["file"], row["path_id"]): row for row in map(json.loads, f)}
with (out / "clip-route-summary.tsv").open("w", newline="") as f:
    writer = csv.writer(f, delimiter="\t")
    writer.writerow("clip route_kind scene scene_anchor_script scene_anchor_path_id scene_anchor_object scene_link_offset settings_intermediate_id settings_intermediate_link_offset selected_prefab_alias settings_path_offset resource_manager_pointer_offset component_file component_path_id component_script clip_pointer_offset".split())
    for clip in labels:
        name = clip["unity_name"]
        record = None
        for owner in owners.values():
            if name not in owner["clips"] or owner["status"] != "active_scene_chain":
                continue
            route = owner["chain"][0]
            scene = owner["scene_anchor"]
            record = ["direct_object_links", scene["file"], scene.get("script"),
                      scene["path_id"], scene.get("owner"), route["pointer_offset"], "", "", "", "", "", owner]
            break
        if not record:
            eligible = []
            for row in routes:
                if name not in row["clips"]:
                    continue
                settings = row["settings_path"]
                direct = [(anchor, "", "") for anchor in row["direct_scene_occurrences"] if anchor["active"]]
                indirect = [(anchor["anchor"], anchor["through_id"], anchor["settings_reference_offset"])
                            for anchor in row["settings_indirection"] if anchor["anchor"]["active"]]
                owner = owners[tuple(row["component"])]
                for anchor, via, via_offset in direct + indirect:
                    scene = anchor["object"]
                    if scene["file"] not in ("level4", "level5", "level6", "level7"):
                        continue
                    eligible.append((len(via) > 0, scene["file"], [
                        "settings_id_with_equipment_indirection" if via else "settings_id",
                        scene["file"], scene.get("script"), scene["path_id"], scene.get("owner"),
                        anchor["id_string_offset"], via, via_offset, settings["prefab_path"],
                        settings["path_string_offset"], settings["resource_manager_pointer_offset"], owner]))
            if eligible:
                record = min(eligible, key=lambda entry: entry[:2])[2]
        assert record is not None, name
        owner = record.pop()
        clip_pointer = next(link["clip_pointer_offset"] for link in owner["clip_links"] if link["name"] == name)
        writer.writerow([name, *record, owner["file"], owner["path_id"], owner["script"], clip_pointer])
