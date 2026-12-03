"""Compare the unencrypted Steam cached manifest with the local depot."""
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import struct
import sys

root, manifest, console, baseline, output = map(Path, sys.argv[1:])

def varint(data, position):
    result = 0
    for shift in range(0, 70, 7):
        byte = data[position]
        position += 1
        result |= (byte & 127) << shift
        if byte < 128:
            return result, position
    raise ValueError("invalid varint")

def fields(data):
    pos = 0
    while pos < len(data):
        key, pos = varint(data, pos)
        field, wire = divmod(key, 8)
        if wire == 0:
            val, pos = varint(data, pos)
        elif wire == 2:
            size, pos = varint(data, pos)
            end = pos + size
            assert end <= len(data)
            val = data[pos:end]
            pos = end
        else:
            raise ValueError(f"unexpected wire type {wire}")
        yield field, val

data = manifest.read_bytes()
pos = 0
sections = {}
while pos < len(data):
    magic, = struct.unpack_from("<I", data, pos)
    pos += 4
    if magic == 0x32C415AB:
        assert pos == len(data)
        break
    count, = struct.unpack_from("<I", data, pos)
    pos += 4
    assert magic not in sections and pos + count <= len(data)
    sections[magic] = data[pos:pos + count]
    pos += count

meta = dict(fields(sections[0x1F4812BE]))
assert meta[1] == 5140531 and meta[2] == 7052439152766848998 and not meta.get(4, 0)
console_matches = [(index, line) for index, line in enumerate(console.read_text(errors="replace").splitlines(), 1)
                   if re.search(r"Downloading depot 5140531 \(|Depot download complete .*depot_5140531", line)]
expected = {line.split("  ", 1)[1].removeprefix("./"): line.split()[0]
            for line in baseline.read_text().splitlines()}
rows = []
assert len(console_matches) >= 2

for key, entry in fields(sections[0x71F617D0]):
    assert key == 1
    attrs = [(k, v) for k, v in fields(entry) if k != 6]
    values = dict(attrs)
    windows_path = PureWindowsPath(values[1].decode("utf-8"))
    assert not windows_path.is_absolute() and ".." not in windows_path.parts
    name = windows_path.as_posix()
    size, flags = values.get(2, 0), values.get(3, 0)
    target = root / name
    kind = "directory" if flags & 64 else "file"
    assert not target.is_symlink()
    sha1_hex = ""
    sha256_hex = ""
    if kind == "directory":
        assert target.is_dir() and size == 0
    else:
        assert target.is_file() and size == target.stat().st_size
        sha1 = hashlib.sha1()
        sha256 = hashlib.sha256()
        with target.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                sha1.update(block)
                sha256.update(block)
        sha1_hex, sha256_hex = sha1.hexdigest(), sha256.hexdigest()
        assert values[5].hex() == sha1_hex and expected[name] == sha256_hex, name
    rows.append([name, kind, size, hex(flags), sha1_hex, sha256_hex, "OK"])
paths = {row[0] for row in rows}
assert len(paths) == len(rows)
assert paths == {p.relative_to(root).as_posix() for p in root.rglob("*")}
assert {r[0] for r in rows if r[1] == "file"} == set(expected)
with (output / "manifest-entries.tsv").open("w", newline="") as stream:
    writer = csv.writer(stream, delimiter="\t")
    writer.writerow("manifest_path kind bytes flags verified_manifest_sha1 verified_phase1_sha256 status".split())
    writer.writerows(sorted(rows))
print(json.dumps({"manifest": str(manifest), "manifest_sha256": hashlib.sha256(data).hexdigest(),
                  "depot_id": meta[1], "manifest_id": meta[2],
                  "creation_time_utc": datetime.fromtimestamp(meta[3], timezone.utc).isoformat(),
                  "names_encrypted": bool(meta.get(4, 0)), "counts": dict(Counter(row[1] for row in rows)),
                  "depot_total_bytes": sum(row[2] for row in rows),
                  "console_source": str(console), "console_lines": console_matches[-2:]}, indent=2))
