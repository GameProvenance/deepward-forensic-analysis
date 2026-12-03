"""Inspect Unity serialized-file object tables and selected object types."""
from bisect import bisect_right
from collections import Counter
import csv
from dataclasses import dataclass
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import sys

class Reader:
    def __init__(self, content, position, limit=None):
        self.content = content
        self.position = position
        self.limit = len(content) if limit is None else limit

    def take(self, length):
        start = self.position
        self.position += length
        assert 0 <= length and self.position <= self.limit
        return self.content[start:self.position]

    def read(self, fmt):
        layout = struct.Struct("<" + fmt)
        return layout.unpack(self.take(layout.size))

    def align(self):
        self.take(-self.position % 4)

    def cstring(self):
        end = self.content.find(b"\0", self.position, self.limit)
        assert end >= 0
        result = self.take(end - self.position).decode("utf-8")
        self.take(1)
        return result

    def string(self):
        length, = self.read("i")
        result = self.take(length).decode("utf-8")
        self.align()
        return result

@dataclass
class Object:
    offset: int
    pathid: int
    size: int
    classid: int
    table_offset: int

class SerializedFile:
    def __init__(self, path):
        self.path = path
        with path.open("rb") as stream:
            self.content = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
        assert int.from_bytes(self.content[8:12], "big") == 22 and self.content[16] == 0
        metadata_size, file_size, data_start = struct.unpack_from(">IQQ", self.content, 20)
        assert file_size == len(self.content)
        r = Reader(self.content, 48, 48 + metadata_size)
        self.version = r.cstring()
        self.platform, type_tree, type_count = r.read("i?i")
        assert not type_tree
        types = [self.read_type(r, False) for _ in range(type_count)]
        count, = r.read("i")
        self.objects = {}
        for _ in range(count):
            r.align()
            row_offset = r.position
            pathid, offset, size, typeindex = r.read("qqIi")
            assert pathid not in self.objects and 0 <= typeindex < len(types)
            assert offset >= 0 and data_start + offset + size <= file_size
            self.objects[pathid] = Object(data_start + offset, pathid, size, types[typeindex], row_offset)
        script_count, = r.read("i")
        for _ in range(script_count):
            r.read("i")
            r.align()
            r.read("q")
        external_count, = r.read("i")
        self.externals = [self.read_external(r) for _ in range(external_count)]
        ref_count, = r.read("i")
        for _ in range(ref_count):
            self.read_type(r, True)
        self.user_info = r.cstring()
        assert r.position == r.limit
        self.in_order = sorted(self.objects.values(), key=lambda obj: obj.offset)
        self.starts = [obj.offset for obj in self.in_order]
        assert all(a.offset + a.size <= b.offset for a, b in zip(self.in_order, self.in_order[1:]))

    @staticmethod
    def read_type(r, is_ref):
        classid, _, scriptindex = r.read("i?h")
        if (is_ref and scriptindex >= 0) or classid == 114:
            r.take(16)
        r.take(16)
        return classid

    @staticmethod
    def read_external(r):
        r.cstring()
        r.take(20)
        return r.cstring()

    def reader(self, obj):
        return Reader(self.content, obj.offset, obj.offset + obj.size)

    def containing(self, offset, size):
        index = bisect_right(self.starts, offset) - 1
        if index >= 0:
            obj = self.in_order[index]
            if offset + size <= obj.offset + obj.size:
                return obj
        return None

    def target_file(self, fileid):
        return self.path.name if fileid == 0 else Path(self.externals[fileid - 1]).name

def audio(r):
    name = r.string()
    load, channels, hz, bits, duration = r.read("iiiif")
    r.take(12)
    source = r.string()
    start, length, compression = r.read("QQi")
    assert r.position == r.limit and channels >= 0 and hz >= 0 and duration >= 0
    return name, source, start, length, duration, hz, channels, bits, compression, load

def mono_script(r):
    name = r.string()
    r.take(20)
    return (name, r.string(), r.string(), r.string())

def serialized_paths(data):
    return sorted(p for p in data.rglob("*") if p.is_file() and (
        p.suffix == ".assets" or re.fullmatch(r"level[0-9]+", p.name) or
        p.name in {"globalgamemanagers", "unity default resources", "unity_builtin_extra"}))



def main(root, out):
    data = next(root.glob("DEEPWARD*_Data"))
    paths = serialized_paths(data)
    files = {path.name: SerializedFile(path) for path in paths}
    scripts = {}
    tagged = []
    audio_rows = []
    counts = []
    names_file = (out / "asset-names.tsv").open("w", newline="")
    names = csv.writer(names_file, delimiter="\t")
    names.writerow("serialized_file class_id path_id object_offset name excerpt".split())
    text_file = (out / "text-assets.jsonl").open("w")
    # Named types with known leading Unity string fields.
    named = {21, 28, 43, 48, 49, 74, 83, 89, 90, 91, 115, 128, 213, 329}
    for container in files.values():
        relpath = str(container.path.relative_to(root))
        counts.append({"file": relpath, "Unity": container.version, "target": container.platform,
                       "objects": len(container.objects), "class_counts": Counter(obj.classid for obj in container.in_order),
                       "externals": container.externals, "user_info": container.user_info})
        for obj in container.in_order:
            r = container.reader(obj)
            if obj.classid == 83:
                clip_name, source, start, length, duration, hz, channels, bits, compression, load = audio(r)
                row = [relpath, obj.pathid, hex(obj.offset), clip_name, source, hex(start), length, round(duration, 6),
                       hz, channels, bits, compression, load]
                audio_rows.append(row)
                if re.search(r"eleven[ _-]*labs|elven[ _-]*labs", clip_name, re.I):
                    tagged.append((container, obj, row))
            if obj.classid == 115:
                scripts[container.path.name, obj.pathid] = mono_script(container.reader(obj))
            if obj.classid not in named:
                continue
            r = container.reader(obj)
            clip_name = r.string()
            excerpt = ""
            if obj.classid == 115:
                excerpt = "/".join(scripts[container.path.name, obj.pathid][1:])
            if obj.classid == 49:
                length, = r.read("i")
                payload_offset = r.position
                payload = r.take(length)
                text = payload.decode("utf-8", errors="replace")
                entry = [relpath, obj.pathid, hex(payload_offset), clip_name, length,
                         hashlib.sha256(payload).hexdigest(), text if "\ufffd" not in text else None]
                print(json.dumps(entry, ensure_ascii=False), file=text_file)
                excerpt = text[:120] if "\ufffd" not in text else "<binary>"
            names.writerow([relpath, obj.classid, obj.pathid, hex(obj.offset), clip_name, excerpt])
    names_file.close()
    text_file.close()

    with (out / "asset-containers.json").open("w") as stream:
        json.dump(counts, stream, indent=2)

    audio_header = "serialized_file path_id object_offset name resource resource_offset bytes duration_s hz channels bits compression load_type"
    with (out / "audio-inventory.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(audio_header.split())
        writer.writerows(audio_rows)
    with (out / "tagged-audio.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow((audio_header + " payload_magic payload_sha256").split())
        for _, _, row in tagged:
            with (data / row[4]).open("rb") as source:
                source.seek(int(row[5], 16))
                sample = source.read(row[6])
            assert len(sample) == row[6]
            writer.writerow(row + [sample[:4].decode("ascii"), hashlib.sha256(sample).hexdigest()])
            (out / "tagged-audio").mkdir(exist_ok=True)
            assert re.fullmatch(r"[A-Za-z0-9_ -]+", row[3])
            (out / "tagged-audio" / (row[3] + ".fsb")).write_bytes(sample)

    with (out / "tagged-audio-references.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow("clip serialized_file pointer_offset object_path_id object_offset class_id record_detail field_offset".split())
        for container in files.values():
            for target, clip, row in tagged:
                indices = ([0] if target == container else []) + [
                    index for index, path in enumerate(container.externals, 1) if Path(path).name == target.path.name]
                for fileid in indices:
                    key = struct.pack("<iq", fileid, clip.pathid)
                    position = container.content.find(key)
                    while position >= 0:
                        obj = container.containing(position, 12)
                        if obj and position % 4 == 0:
                            detail = ""
                            r = container.reader(obj)
                            if obj.classid == 114:
                                r.take(16)
                                script_file, script_path = r.read("iq")
                                if 0 <= script_file <= len(container.externals):
                                    script = scripts.get((container.target_file(script_file), script_path))
                                    if script:
                                        detail = ".".join((script[3], script[2], script[1]))
                                detail += " name=" + r.string()
                            elif obj.classid == 49:
                                detail = r.string()
                            writer.writerow([row[3], container.path.relative_to(root), hex(position), obj.pathid,
                                             hex(obj.offset), obj.classid, detail, position - obj.offset])
                        position = container.content.find(key, position + 1)
    print(len(files), sum(x["objects"] for x in counts), len(audio_rows), len(tagged))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
