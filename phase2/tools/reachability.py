"""Trace tagged AudioClips from checked Unity objects and build scenes."""
from collections import defaultdict, deque
import csv
from functools import lru_cache
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from assets import SerializedFile, Reader, mono_script, serialized_paths

root, phase = map(Path, sys.argv[1:])
out = phase / "evidence"
files = {p.name: SerializedFile(p) for p in serialized_paths(root / "DEEPWARD_Demo_Data")}
scenes = {}
resource_keys = defaultdict(list)
global_file = files["globalgamemanagers"]
build = next(obj for obj in global_file.in_order if obj.classid == 141)
index_position = global_file.content.find(b"Assets/Scenes/StartScene.unity", build.offset, build.offset + build.size)
assert build.offset < index_position < build.offset + build.size
read = Reader(global_file.content, index_position - 8, build.offset + build.size)
count, = read.read("I")
for i in range(count):
    scene_offset = read.position + 4
    scene = read.string()
    assert scene.endswith(".unity") and f"level{i}" in files
    scenes[f"level{i}"] = (scene, hex(scene_offset))

def target(file, pair):
    file_id, path_id = pair
    if not path_id or not 0 <= file_id <= len(files[file].externals):
        return None
    target_file = files[file].target_file(file_id)
    if target_file in files and path_id in files[target_file].objects:
        return target_file, path_id
    return None

def obj_of(key):
    file, path_id = key
    return files[file].objects[path_id]

def reader(key):
    return files[key[0]].reader(obj_of(key))

def ptr(r, file):
    offset = r.position
    return target(file, r.read("iq")), offset

@lru_cache(None)
def gameobject(key):
    read = reader(key)
    count, = read.read("I")
    components = [ptr(read, key[0]) for _ in range(count)]
    layer, = read.read("I")
    name = read.string()
    tag, active = read.read("H?")
    assert read.position == read.limit or read.position + 1 == read.limit
    return name, active, components

@lru_cache(None)
def component(key):
    read = reader(key)
    go, _ = ptr(read, key[0])
    enabled, = read.read("?3x")
    script, _ = ptr(read, key[0])
    name = read.string()
    assert go is None or obj_of(go).classid == 1
    if script and obj_of(script).classid == 115:
        _, cls, namespace, assembly = mono_script(reader(script))
        return go, enabled, f"{assembly}/{namespace}.{cls}", name, read.position
    return go, enabled, "", name, read.position

@lru_cache(None)
def parents(key):
    activated = []
    while key:
        name, active, components = gameobject(key)
        activated.append((name, active))
        parent = None
        for transform, _ in components:
            if transform and obj_of(transform).classid in (4, 224):
                read = reader(transform)
                assert ptr(read, key[0])[0] == key
                read.take(40)
                count, = read.read("I")
                read.take(count * 12)
                parent_transform, _ = ptr(read, key[0])
                if parent_transform and obj_of(parent_transform).classid in (4, 224):
                    parent, _ = ptr(reader(parent_transform), parent_transform[0])
                break
        if parent == key or len(activated) > 40:
            raise ValueError(f"invalid transform ancestry for {key}")
        key = parent
    return list(reversed(activated))

def describe(key):
    row = obj_of(key)
    result = {"file": key[0], "path_id": key[1], "class_id": row.classid,
              "object_offset": hex(row.offset)}
    if key[0] in scenes:
        result["scene"] = scenes[key[0]][0]
    if row.classid == 114:
        go, enabled, script, name, _ = component(key)
        result.update({"script": script, "enabled": enabled, "serialized_name": name})
        if go:
            result["owner"] = gameobject(go)[0]
            result["owner_pathid"] = go[1]
            result["owner_active"] = gameobject(go)[1]
    elif row.classid == 1:
        name, active, _ = gameobject(key)
        result.update({"owner": name, "owner_pathid": key[1], "owner_active": active})
    if key in resource_keys:
        result["resources_aliases"] = [name for name, _ in resource_keys[key]]
    return result

rm = next(obj for obj in global_file.in_order if obj.classid == 147)
r = global_file.reader(rm)
count, = r.read("I")
for _ in range(count):
    key = r.string()
    obj, offset = ptr(r, global_file.path.name)
    if obj:
        resource_keys[obj].append((key, hex(offset)))

with (phase.parent / "evidence" / "tagged-audio-references.tsv").open() as f:
    rows = list(csv.DictReader(f, delimiter="\t"))
accepted = [r for r in rows if r["class_id"] == "114" and r["record_detail"].startswith("Assembly-CSharp.")]
initial_keys = {(Path(r["serialized_file"]).name, int(r["object_path_id"])) for r in accepted}

allowed_classes = {1, 4, 82, 114, 224, 320, 1001, 1001480554}
search_tables = {name: defaultdict(list) for name in files}
for name, file in files.items():
    for index, external in enumerate(file.externals, 1):
        search_tables[Path(external).name][name].append(index)
    search_tables[name][name].append(0)

@lru_cache(None)
def incoming(dest):
    out = []
    for name, file_ids in search_tables[dest[0]].items():
        file = files[name]
        for file_id in file_ids:
            pattern = struct.pack("<iq", file_id, dest[1])
            pos = file.content.find(pattern)
            while pos >= 0:
                ob = file.containing(pos, 12)
                if ob and pos % 4 == 0 and ob.classid in allowed_classes:
                    src = name, ob.pathid
                    if src != dest and not (ob.classid == 114 and not component(src)[2].startswith("Assembly-CSharp/")):
                        label = "aligned_field_candidate"
                        if ob.classid == 114:
                            if pos == ob.offset and component(src)[0] == dest:
                                label = "component_to_gameobject"
                            elif pos < component(src)[4]:
                                pos = file.content.find(pattern, pos + 1)
                                continue
                            else:
                                label = "game_mono_behaviour_field"
                        elif ob.classid == 1:
                            if (dest, pos) in gameobject(src)[2]:
                                label = "gameobject_component_list"
                            else:
                                pos = file.content.find(pattern, pos + 1)
                                continue
                        elif ob.classid in (4, 224):
                            pos = file.content.find(pattern, pos + 1)
                            continue
                        out.append((src, pos, label))
                pos = file.content.find(pattern, pos + 1)
    return out

def scene_status(key):
    if key[0] not in scenes:
        return None
    if obj_of(key).classid == 114:
        go, enabled, script, _, _ = component(key)
        if not go or not script.startswith("Assembly-CSharp/"):
            return None
    elif obj_of(key).classid == 1:
        go, enabled = key, True
    else:
        return None
    hierarchy = parents(go)
    return bool(enabled and all(active for _, active in hierarchy)), hierarchy

# Reverse only structurally typed links or scoped game-script fields. Once a
# prefab member is identified, its transform parents are useful prefab anchors.
def precursor(key):
    yield from incoming(key)
    obj = obj_of(key)
    if obj.classid != 1:
        return
    for transform, _ in gameobject(key)[2]:
        if not transform or obj_of(transform).classid not in (4, 224):
            continue
        yield from incoming(transform)
        r = reader(transform)
        r.take(52)
        count, = r.read("I")
        r.take(count * 12)
        parent_transform, offset = ptr(r, transform[0])
        if parent_transform and obj_of(parent_transform).classid in (4, 224):
            parent, _ = ptr(reader(parent_transform), parent_transform[0])
            if parent:
                yield parent, offset, "child_transform_parent_pointer"

def chain(start):
    queue = deque([(start, [])])
    marked = {start}
    best = None
    while queue:
        key, route = queue.popleft()
        scene = scene_status(key)
        if scene:
            if scene[0]:
                return ("active_scene_chain", key, route, scene)
            if best is None:
                best = ("inactive_scene_chain", key, route, scene)
        if len(route) >= 5 or len(marked) > 480:
            continue
        for origin, offset, kind in precursor(key):
            if origin in marked:
                continue
            # Avoid tracing generic assets through their component back-pointers.
            if kind == "component_to_gameobject":
                continue
            if kind == "game_mono_behaviour_field" and offset - obj_of(origin).offset not in range(32, 1024 * 1024):
                continue
            marked.add(origin)
            queue.append((origin, [(origin, offset, kind, key)] + route))
    return best

def main():
    chains = {}
    with (out / "component-reachability.jsonl").open("w") as f:
        for key in sorted(initial_keys):
            go, enabled, script, name, start = component(key)
            chain_match = chain(key)
            details = describe(key)
            if go:
                details["prefab_hierarchy"] = parents(go)
            details["clips"] = [r["clip"] for r in accepted
                                if Path(r["serialized_file"]).name == key[0] and int(r["object_path_id"]) == key[1]]
            details["clip_links"] = [{"name": r["clip"], "clip_pointer_offset": r["pointer_offset"]}
                                     for r in accepted if Path(r["serialized_file"]).name == key[0] and int(r["object_path_id"]) == key[1]]
            if chain_match:
                status, endpoint, route, state = chain_match
                details["status"] = status
                details["scene_anchor"] = describe(endpoint)
                details["scene_anchor_hierarchy"] = state[1]
                details["chain"] = [{"source": describe(src), "pointer_offset": hex(position),
                                     "evidence_kind": kind, "target": describe(dest)}
                                    for src, position, kind, dest in route]
            else:
                details["status"] = "prefab_or_asset_only"
            chains[key] = details
            print(json.dumps(details), file=f, flush=True)

    with (out / "scene-build-list.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(["serialized_file", "build_scene_path", "globalgamemanagers_path_offset"])
        writer.writerows([name, *scene] for name, scene in scenes.items())

    with (out / "clip-reachability.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow("clip clip_pointer component_file component_pathid component_type component_owner status anchor_file anchor_pathid anchor_script anchor_scene".split())
        for ref in accepted:
            key = Path(ref["serialized_file"]).name, int(ref["object_path_id"])
            row = chains[key]
            scene = row.get("scene_anchor", {})
            writer.writerow([ref["clip"], ref["pointer_offset"], key[0], key[1], row["script"],
                             row.get("owner", ""), row["status"], scene.get("file", ""),
                             scene.get("path_id", ""), scene.get("script", ""), scene.get("scene", "")])
    print(json.dumps({"scene_count": len(scenes), "resource_index_entries": count,
                      "component_count": len(chains), "clips": len({ref["clip"] for ref in accepted})}))


if __name__ == "__main__":
    main()
