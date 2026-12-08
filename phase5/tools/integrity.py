"""Verify Steam manifest content, compare SHA-256 inventories and check a final reread."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import csv
import hashlib
import json
from pathlib import Path, PureWindowsPath
import struct

DEPOT = 5140531
BUILDS = {"october": 7052439152766848998, "december": 6350116813395597530}

# Steam manifest protobuf wire format, following phase2/tools/verify_manifest.py.
def varint(data, position):
    result = 0
    for shift in range(0, 70, 7):
        byte = data[position]
        position += 1
        result |= (byte & 127) << shift
        if byte < 128:
            return result, position
    raise ValueError("Invalid varint")

def fields(data):
    position = 0
    while position < len(data):
        key, position = varint(data, position)
        field, wire = divmod(key, 8)
        value, position = varint(data, position)
        if wire == 2:
            end = position + value
            assert end <= len(data)
            value = data[position:end]
            position = end
        else:
            assert wire == 0
        yield field, value

def manifest_entries(path, manifest_id):
    data = path.read_bytes()
    position = 0
    sections = {}
    while position < len(data):
        magic, = struct.unpack_from("<I", data, position)
        position += 4
        if magic == 0x32C415AB:
            assert position == len(data)
            break
        size, = struct.unpack_from("<I", data, position)
        position += 4
        assert magic not in sections and position + size <= len(data)
        sections[magic] = data[position:position + size]
        position += size
    else:
        raise ValueError("Missing manifest end marker")
    meta = dict(fields(sections[0x1F4812BE]))
    assert (meta[1], meta[2], bool(meta.get(4))) == (DEPOT, manifest_id, False)
    rows = {}
    for field, entry in fields(sections[0x71F617D0]):
        assert field == 1
        values = dict((k, v) for k, v in fields(entry) if k != 6)
        name = PureWindowsPath(values[1].decode("utf-8"))
        assert not name.anchor and ".." not in name.parts and name.as_posix() not in rows
        flags = values.get(3, 0)
        is_dir = bool(flags & 64)
        rows[name.as_posix()] = ("directory" if is_dir else "file", values.get(2, 0),
                                "" if is_dir else values[5].hex(), hex(flags))
    return rows, {
        "depot_id": meta[1], "manifest_id": meta[2], "names_encrypted": bool(meta.get(4)),
        "creation_time_utc": datetime.fromtimestamp(meta[3], timezone.utc).isoformat(),
        "manifest_sha256": hashlib.sha256(data).hexdigest(),
    }

def snapshot(root):
    rows = {}
    if not root.is_dir() or root.is_symlink():
        return rows
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            rows[name] = ("unsupported", 0, "", "")
        elif path.is_dir():
            rows[name] = ("directory", 0, "", "")
        else:
            sha1, sha256 = hashlib.sha1(), hashlib.sha256()
            size = 0
            with path.open("rb") as stream:
                while block := stream.read(4 << 20):
                    size += len(block)
                    sha1.update(block)
                    sha256.update(block)
            rows[name] = ("file", size, sha1.hexdigest(), sha256.hexdigest())
    return rows

def write_tsv(path, headings, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(headings)
        writer.writerows(rows)

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")

def verify(args):
    old_baseline = {}
    for line in args.baseline.read_text().splitlines():
        digest, path = line.split("  ", 1)
        path = path.removeprefix("./")
        assert path not in old_baseline
        old_baseline[path] = digest
    console = args.console.read_text(errors="replace").splitlines()
    identities, inventory = {}, {}
    for build, root in (("october", args.october), ("december", args.december)):
        manifest_id = BUILDS[build]
        expected, identity = manifest_entries(args.cache / f"{DEPOT}_{manifest_id}.manifest", manifest_id)
        observed = snapshot(root)
        inventory[build] = observed
        paths = sorted(expected.keys() | observed.keys())
        rows = []
        for name in paths:
            present = observed.get(name, ("missing", "", "", ""))
            target = expected.get(name, ("unlisted", "", "", ""))
            rows.append([name, *target, *present, "OK" if present[:3] == target[:3] else "MISMATCH"])
        results = {name: ("OK" if observed.get(name, ("", "", "", ""))[3] == digest else "MISMATCH")
                   for name, digest in old_baseline.items()} if build == "october" else {}
        if build == "october":
            for name, values in observed.items():
                if values[0] == "file" and name not in old_baseline:
                    results[name] = "UNLISTED"
            write_tsv(args.out / "october-original-baseline-check.tsv",
                      ["path", "original_sha256", "observed_sha256", "status"],
                      ([p, old_baseline.get(p, ""), observed.get(p, ("", "", "", ""))[3], results[p]]
                       for p in sorted(results)))
        write_tsv(args.out / f"{build}-manifest-verification.tsv",
                  ["path", "manifest_kind", "manifest_bytes", "manifest_sha1", "manifest_flags",
                   "observed_kind", "observed_bytes", "observed_sha1", "observed_sha256", "status"], rows)
        (args.out / f"{build}-sha256-before.txt").write_text(
            "".join(f"{v[3]}  ./{p}\n" for p, v in observed.items() if v[0] == "file"))
        completions = [[i, line.split(' : ', 1)[0] + f" : app_5140530/depot_{DEPOT} (manifest {manifest_id})"]
                       for i, line in enumerate(console, 1)
                       if "Depot download complete" in line and "app_5140530" in line
                       and "depot_5140531" in line and f"(manifest {manifest_id})" in line]
        identity.update({"steam_app": 5140530, "steam_console_completions_line_and_excerpt": completions,
                         "observed_counts": dict(Counter(v[0] for v in observed.values())),
                         "observed_bytes": sum(v[1] for v in observed.values()),
                         "manifest_status": dict(Counter(row[-1] for row in rows)),
                         "original_sha256_status": dict(Counter(results.values()))})
        identities[build] = identity
        if build == "october" and (not observed or any(s != "OK" for s in results.values())
                                   or any(row[-1] != "OK" for row in rows)):
            inventory["october"] = {p: (v[0], v[1], v[2], old_baseline.get(p, "")) for p, v in expected.items()}
            identity["comparison_source"] = "retained SHA-256 baseline and cached Steam manifest"
        else:
            identity["comparison_source"] = "verified depot"
    write_json(args.out / "build-identity.json", identities)
    if not identities["december"]["steam_console_completions_line_and_excerpt"] or (
            set(identities["december"]["manifest_status"]) != {"OK"}):
        raise SystemExit("December identity could not be confirmed")
    old, new = inventory.values()
    rows = []
    for path in sorted(old.keys() | new.keys()):
        a = old.get(path, ("", "", "", ""))
        b = new.get(path, ("", "", "", ""))
        status = "added" if not a[0] else "removed" if not b[0] else "unchanged" if a == b else "changed"
        rows.append([path, status, a[0], b[0], a[1], b[1], a[3], b[3]])
    write_tsv(args.out / "file-change-inventory.tsv",
              "path status october_kind december_kind october_bytes december_bytes october_sha256 december_sha256".split(),
              rows)
    write_json(args.out / "file-change-summary.json", {
        kind: dict(Counter(row[1] for row in rows if kind in (row[2], row[3])))
        for kind in ("file", "directory")
    })

def reread(args):
    passed = True
    for build, root in (("october", args.october), ("december", args.december)):
        observed = snapshot(root)
        with (args.out / f"{build}-manifest-verification.tsv").open(newline="") as stream:
            initial = {r["path"]: (r["observed_kind"], int(r["observed_bytes"]),
                                   r["observed_sha1"], r["observed_sha256"])
                       for r in csv.DictReader(stream, delimiter="\t") if r["observed_kind"] != "missing"}
        rows = []
        for name in sorted(initial.keys() | observed.keys()):
            before, after = initial.get(name), observed.get(name)
            rows.append([name, after[0] if after else "", after[1] if after else "",
                         before[3] if before else "", after[3] if after else "",
                         "OK" if before == after else "MISMATCH"])
        passed &= initial == observed
        write_tsv(args.out / f"{build}-after-check.tsv",
                  "path kind bytes before_sha256 after_sha256 status".split(), rows)
    if not passed:
        raise SystemExit("Depot contents changed during analysis")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "reread"))
    for name in ("october", "december", "out", "cache", "console", "baseline"):
        parser.add_argument(f"--{name}", type=Path, required=name in ("october", "december", "out"))
    args = parser.parse_args()
    (verify if args.action == "verify" else reread)(args)
