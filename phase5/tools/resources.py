"""Compare Unity texture payloads, localizations and selected project metadata."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import sys

from integrity import write_json, write_tsv

workspace, december, phase = (Path(v).resolve() for v in sys.argv[1:])
old_root = workspace / "steam-october-original"
out = phase / "evidence"
sys.path.insert(0, str(workspace / "phase3/tools"))
from assets import SerializedFile, serialized_paths

source = workspace / "phase2/tools/reachability.py"

def load_helpers(root):
    original, separator, _ = source.read_text().partition('\nwith (phase.parent / "evidence"')
    assert separator
    assert original.count("root, phase = map(Path, sys.argv[1:])") == 1
    original = original.replace("root, phase = map(Path, sys.argv[1:])", "root, phase = depot, target_phase")
    namespace = {"__file__": str(source), "depot": root, "target_phase": phase}
    exec(compile(original, str(source), "exec"), namespace)
    return namespace

def texture_catalog(root):
    rows, videos = [], []
    base = root / "DEEPWARD_Demo_Data"
    resources = {}
    for path in serialized_paths(base):
        file = SerializedFile(path)
        for obj in file.in_order:
            if obj.classid not in (28, 329):
                continue
            reader = file.reader(obj)
            name = reader.string()
            if obj.classid == 329:
                original = reader.string()
                reader.take(24)
                rate, frames, fmt = reader.read("dQI")
                arrays = reader.read("4I")
                assert arrays == (0, 0, 0, 0), (name, arrays)
                resource = reader.string()
                pos, size = reader.read("QQ")
                assert reader.limit - reader.position == 2
                with (base / resource).open("rb") as stream:
                    stream.seek(pos)
                    payload = stream.read(size)
                assert len(payload) == size and payload[4:8] == b"ftyp"
                videos.append([path.name, obj.pathid, hex(obj.offset), name, original, rate, frames,
                               fmt, resource, hex(pos), size, hashlib.sha256(payload).hexdigest()])
                continue
            _, width, height, size, _, fmt, mips = reader.read("7i")
            assert width >= 0 and height >= 0 and size >= 0
            end = reader.limit
            storage = "unresolved"
            location, content_pos, digest = "", 0, ""
            for item in re.compile(rb"[A-Za-z0-9_ .-]+\.resS").finditer(file.content, max(end-192, reader.position), end):
                start = item.start()
                if start < obj.offset+16 or start % 4 or item.end() + (-item.end() % 4) != end:
                    continue
                pos, stored_size, path_length = struct.unpack_from("<QII", file.content, start - 16)
                location = item[0].decode()
                target = base / location
                if path_length != len(item[0]) or not target.is_file() or pos + stored_size > target.stat().st_size:
                    location = ""
                    continue
                if target not in resources:
                    with target.open("rb") as stream:
                        resources[target] = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
                content_pos, size = pos, stored_size
                storage = "streamed"
                digest = hashlib.sha256(memoryview(resources[target])[pos:pos+size]).hexdigest()
                break
            if storage == "unresolved" and file.content[end-16:end] == bytes(16):
                content_pos = end - 16 - ((size+3)//4*4)
                if content_pos >= reader.position + 4 and struct.unpack_from(
                        "<I", file.content, content_pos-4)[0] == size:
                    storage = "inline"
                    location = path.relative_to(base).as_posix()
                    digest = hashlib.sha256(memoryview(file.content)[content_pos:content_pos+size]).hexdigest()
            rows.append([path.relative_to(base).as_posix(), obj.pathid, hex(obj.offset), name, width, height,
                         fmt, mips, storage, location, hex(content_pos) if storage != "unresolved" else "",
                         size, digest])
        file.content.close()
    for data in resources.values():
        data.close()
    return rows, videos

def read_tsv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

def from_text(path):
    return {row[3]: row for row in (json.loads(line) for line in path.read_text().splitlines())}

def definitions(a, b, names, destination):
    oct = Counter(tuple(r[k] for k in names) for r in a)
    dec = Counter(tuple(r[k] for k in names) for r in b)
    rows = [[*(key), oct[key], dec[key]] for key in sorted(oct.keys() | dec.keys()) if oct[key] != dec[key]]
    write_tsv(out / destination, [*names, "october_count", "december_count"], rows)
    return {"october": sum(oct.values()), "december": sum(dec.values()),
            "added": sum((dec - oct).values()), "removed": sum((oct - dec).values())}

def settings(root):
    b = load_helpers(root)
    output = []
    for name, file in b["files"].items():
        for obj in file.in_order:
            if obj.classid != 114:
                continue
            key = name, obj.pathid
            go, _, script, named, start = b["component"](key)
            if not script.startswith("Assembly-CSharp/") or (go and not re.search(
                    r"Conversation|Dialogue|SpawnZone|GameplayDirector", script)):
                continue
            if not go and not (named and re.search(r"Game\.Settings\.|Conversation|Dialogue", script)):
                continue
            owner = '/'.join(n for n, _ in b["parents"](go)) if go else ""
            strings = []
            # Length and padding checked independently. Restrict to readable strings;
            # omitted if they resemble a synthetic ID or numeric/binary data.
            for pos in range(start, obj.offset + obj.size - 8, 4):
                count = struct.unpack_from("<I", file.content, pos)[0]
                end = pos + 4 + count
                if not 5 <= count <= 8192 or end + (-end % 4) > obj.offset+obj.size:
                    continue
                if file.content[end:end+(-end % 4)] != bytes(-end % 4):
                    continue
                try:
                    value = file.content[pos+4:end].decode()
                except UnicodeDecodeError:
                    continue
                if not value[0].isalpha() or sum(ch.isalnum() for ch in value) < 4:
                    continue
                if any(ord(ch) < 32 and ch not in "\n\r\t" for ch in value) or any(
                        not ch.isprintable() and ch not in "\n\r\t" for ch in value):
                    continue
                strings.append(value)
            output.append([name, script, named, owner, obj.pathid, hex(obj.offset), obj.size, strings])
    return output

def main():
    summaries, catalogs = {}, {}
    for label, root in (("october", old_root), ("december", december)):
        rows, video = texture_catalog(root)
        catalogs[label] = rows
        write_tsv(out / f"{label}-textures.tsv",
                  "container path_id object_offset name width height format mip_count storage payload_file payload_offset payload_bytes payload_sha256".split(), rows)
        write_tsv(out / f"{label}-tutorial-videos.tsv",
                  "container path_id object_offset name unity_source rate frames format resource offset bytes sha256".split(), video)
        summaries[label] = {"textures": len(rows), "texture_storage": dict(Counter(r[8] for r in rows)),
                            "video_clips": len(video)}
    a, b = catalogs.values()
    compare = defaultdict(lambda: [[], []])
    for side, catalog in enumerate((a, b)):
        for row in catalog:
            compare[(row[0], row[3])][side].append(row)
    comparisons = []
    for (container, name), (older, newer) in sorted(compare.items()):
        def keys(rows):
            return Counter(tuple(r[4:8]) + (r[-1],) for r in rows)
        status = ("added in container" if not older else "removed from container" if not newer else
                  "payload unresolved" if any(not r[-1] for r in older+newer) else
                  "unchanged payloads" if keys(older) == keys(newer) else "changed payloads or import")
        comparisons.append([container, name, status, len(older), len(newer),
                            ",".join(str(r[1]) for r in older), ",".join(str(r[1]) for r in newer),
                            ",".join(r[-1] for r in older), ",".join(r[-1] for r in newer)])
    write_tsv(out / "texture-comparison.tsv",
              "container name status october_count december_count october_path_ids december_path_ids october_payload_hashes december_payload_hashes".split(), comparisons)
    summaries["texture_comparison"] = dict(Counter(r[2] for r in comparisons))

    a = from_text(workspace / "evidence/text-assets.jsonl")
    b = from_text(phase / "work/december-assets/text-assets.jsonl")
    write_tsv(out / "text-asset-comparison.tsv",
              "name october_bytes december_bytes october_sha256 december_sha256 status".split(),
              ([name, a.get(name, [""]*6)[4], b.get(name, [""]*6)[4], a.get(name, [""]*6)[5],
                b.get(name, [""]*6)[5], "added" if name not in a else "removed" if name not in b else
                "unchanged" if a[name][5] == b[name][5] else "changed"] for name in sorted(a.keys() | b.keys())))
    changes = []
    for lang in sorted(a.keys() & b.keys()):
        if a[lang][5] == b[lang][5] or not re.fullmatch(r"[a-z]{2}(?:-[A-Za-z]+)?", lang):
            continue
        old_lines, new_lines = [Counter(entry[-1].splitlines()) for entry in (a[lang], b[lang])]
        for diff, status in ((new_lines-old_lines, "added"), (old_lines-new_lines, "removed")):
            changes.extend([lang, status, n, text] for text, n in diff.items())
    write_tsv(out / "localization-line-delta.tsv", ["language", "status", "count", "line"], changes)

    p1, p5 = workspace / "evidence", phase / "work/december-metadata"
    for table, names in (("assemblies", ["assembly"]), ("types", ["assembly", "namespace", "type"]),
                         ("methods", ["assembly", "namespace", "type", "method", "parameter_count"]),
                         ("project-fields", ["assembly", "namespace", "type", "field"])):
        a = read_tsv(p1/f"{table}.tsv")
        b = read_tsv(p5/f"{table}.tsv")
        if table != "assemblies":
            a = [r for r in a if r["assembly"] == "Assembly-CSharp.dll"]
            b = [r for r in b if r["assembly"] == "Assembly-CSharp.dll"]
        summaries[table] = definitions(a, b, names, f"metadata-{table}-delta.tsv")

    old_settings = settings(old_root)
    new_settings = settings(december)
    grouped = defaultdict(lambda: [[], []])
    for side, values in enumerate((old_settings, new_settings)):
        for row in values:
            grouped[tuple(row[:4])][side].append(row[4:])
    output = []
    for key, (a, b) in sorted(grouped.items()):
        def signature(rows):
            return Counter((r[-2], tuple(r[-1])) for r in rows)
        if signature(a) != signature(b):
            diff_a = Counter(v for row in a for v in row[-1])
            diff_b = Counter(v for row in b for v in row[-1])
            output.append([*key, len(a), len(b), json.dumps([r[:3] for r in a]),
                           json.dumps([r[:3] for r in b]),
                           json.dumps(list((diff_a-diff_b).elements()), ensure_ascii=False),
                           json.dumps(list((diff_b-diff_a).elements()), ensure_ascii=False)])
    write_tsv(out / "gameplay-settings-and-dialogue-indicators.tsv",
              "file script setting owner october_count december_count october_object_coordinates december_object_coordinates october_only_strings december_only_strings".split(),
              output)
    summaries["selected_mono_behaviour_records"] = {
        "october": len(old_settings), "december": len(new_settings), "delta_groups": len(output)}
    write_json(out / "resource-code-summary.json", summaries)

if __name__ == "__main__":
    main()
