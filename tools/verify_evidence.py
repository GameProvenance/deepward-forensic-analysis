"""Record exact metadata attribute owners, FSB headers, and depot inventory."""
from bisect import bisect_right
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys

root, out = map(Path, sys.argv[1:])
layout = json.loads((out / "il2cpp-layout.json").read_text())
sections = layout["metadata_sections"]
metadata_path = "DEEPWARD_Demo_Data/il2cpp_data/Metadata/global-metadata.dat"
metadata = (root / metadata_path).read_bytes()

def rows(file):
    with (out / file).open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

def write_tsv(file, header, records):
    with (out / file).open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(header.split())
        writer.writerows(records)

def attribute_owners():
    data_base, _, _ = sections["attributeData"]
    range_base, range_size, _ = sections["attributeDataRange"]
    ranges = list(struct.iter_unpack("<II", metadata[range_base:range_base + range_size]))
    starts = [data_base + pos for _, pos in ranges]
    method_base, _, _ = sections["methods"]
    method = next(row for row in rows("methods.tsv") if
                  row["type"] == "InternalsVisibleToAttribute" and row["method"] == ".ctor")
    constructor_index = (int(method["metadata_offset"], 16) - method_base) // 30
    modules = []
    for assembly in rows("assemblies.tsv"):
        start, count = struct.unpack_from("<iI", metadata, int(assembly["image_offset"], 16) + 28)
        modules.append((assembly["assembly"], start, start + count))

    for term in (b"Unity.AI.Assistant.Editor", b"Unity.AI.Assistant.Bridge.Editor"):
        position = metadata.index(term)
        index = bisect_right(starts, position) - 1
        start, end = starts[index:index + 2]
        owners = [name for name, left, right in modules if left <= index < right]
        assert len(owners) == 1 and ranges[index][0] == 0x20000001
        first = metadata[start]
        if first < 0x80:
            length, count_width = first, 1
        else:
            assert first < 0xc0
            length, count_width = ((first & 0x7f) << 8) | metadata[start + 1], 2
        constructors = struct.unpack_from(f"<{length}I", metadata, start + count_width)
        assert constructor_index in constructors and position + len(term) < end
        # Read the exact suffix of one-string attributes from this record to the
        # end of the assembly blob, and align it with the constructor vector.
        position_in_arguments = position - 5
        trailing = 0
        while position_in_arguments < end:
            assert metadata[position_in_arguments:position_in_arguments + 4] == b"\x01\0\0\x0e"
            encoded = metadata[position_in_arguments + 4]
            assert encoded < 0x80 and encoded % 2 == 0
            position_in_arguments += 5 + encoded // 2
            trailing += 1
        assert position_in_arguments == end and constructors[-trailing] == constructor_index
        yield [metadata_path, hex(position), term.decode(), owners[0], index, hex(start), hex(end),
               hex(ranges[index][0]), length, constructors.count(constructor_index), constructor_index,
               hex(int(method["metadata_offset"], 16))]

def fsb_headers():
    for row in rows("tagged-audio.tsv"):
        path = out / "tagged-audio" / (row["name"] + ".fsb")
        data = path.read_bytes()
        magic, version, streams, sample_header, name_table, payload, codec, _, flags = struct.unpack_from(
            "<4s8I", data)
        assert magic == b"FSB5" and version == 1 and streams == 1
        start = 0x3c + sample_header + name_table
        assert start + payload == len(data) == int(row["bytes"])
        assert hashlib.sha256(data).hexdigest() == row["payload_sha256"]
        packed, = struct.unpack_from("<Q", data, 0x3c)
        samples = packed >> 34
        assert abs(samples / int(row["hz"]) - float(row["duration_s"])) < 0.001
        assert ((packed >> 7) & 0x07ffffff) == 0
        assert {0: 2, 2: 7}[int(row["compression"])] == codec
        pcm_hash = ""
        if codec == 2:
            assert flags & 1 == 0 and int(row["bits"]) == 16
            audio_bytes = samples * int(row["channels"]) * 2
            assert 0 <= payload - audio_bytes < 64
            pcm_hash = hashlib.sha256(data[start:start + audio_bytes]).hexdigest()
        yield [row["name"], version, streams, sample_header, name_table, payload, hex(codec), samples,
               hex(flags), pcm_hash]

def provenance_inventory():
    hashes = {}
    for line in (out / "sha256-before.txt").read_text().splitlines():
        value, path = line.split("  ", 1)
        hashes[path.removeprefix("./")] = value
    kinds = {}
    for line in (out / "file-types.txt").read_text().splitlines():
        path, kind = line.split(":", 1)
        kinds[path.removeprefix("./")] = kind.strip()
    counts = Counter()
    paths = sorted(x for x in root.rglob("*") if x.is_file())
    for path in paths:
        relpath = str(path.relative_to(root))
        stat = path.stat()
        counts["files"] += 1
        counts["bytes"] += stat.st_size
        yield [relpath, stat.st_size, stat.st_mtime_ns, hashes[relpath], kinds[relpath]]
    assert len(paths) == len(hashes) == len(kinds)
    print(json.dumps(counts))

write_tsv("ai-assistant-attributes.tsv",
          "metadata_file text_offset text owner attribute_range blob_start blob_end token constructors matching_constructor_count ctor_index ctor_metadata_offset",
          attribute_owners())
write_tsv("fsb-headers.tsv", "clip fsb_version subsounds sample_header_bytes name_table_bytes data_bytes codec samples flags pcm_sha256",
          fsb_headers())
write_tsv("inventory.tsv", "depot_relative_path bytes modification_time_ns sha256 file_heuristic", provenance_inventory())
