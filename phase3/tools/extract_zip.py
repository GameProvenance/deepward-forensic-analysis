"""Extract validated regular ZIP members using exclusive, non-executable files."""
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import stat
import sys
import unicodedata
import zipfile

archive, phase = map(Path, sys.argv[1:])
destination = phase / "work" / "itch-build"
evidence = phase / "evidence"
before = (evidence / "itch-archive-before.sha256").read_text().split()[0]
with archive.open("rb") as raw:
    assert hashlib.file_digest(raw, "sha256").hexdigest() == before
with zipfile.ZipFile(archive) as source:
    records = source.infolist()
    paths = {}
    total_bytes = sum(record.file_size for record in records)
    assert 0 < total_bytes <= 8 * 1024**3
    for record in records:
        name = record.filename
        path = PurePosixPath(name)
        kind = stat.S_IFMT(record.external_attr >> 16)
        assert record.orig_filename == name
        assert path.parts and not path.is_absolute() and not PureWindowsPath(name).drive
        assert "\\" not in name and ":" not in name and not any(ord(c) < 32 for c in name)
        assert all(part not in ("", ".", "..") for part in name.rstrip("/").split("/"))
        assert not record.flag_bits & 1
        assert kind in (0, stat.S_IFDIR if record.is_dir() else stat.S_IFREG)
        assert record.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
        key = unicodedata.normalize("NFC", path.as_posix()).casefold()
        assert key not in paths
        paths[key] = record.is_dir()
    for name in paths:
        assert all(paths.get(str(parent), True) for parent in PurePosixPath(name).parents)
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    with (evidence / "itch-extracted-inventory.tsv").open("w", newline="") as log:
        writer = csv.writer(log, delimiter="\t")
        writer.writerow(["member", "kind", "bytes", "compressed_bytes", "zip_crc32", "sha256",
                         "dos_timestamp_local_unspecified", "central_directory_extra_hex"])
        for record in records:
            target = destination / PurePosixPath(record.filename)
            digest = hashlib.sha256()
            kind = "directory" if record.is_dir() else "file"
            if record.is_dir():
                target.mkdir(mode=0o700, parents=True, exist_ok=True)
            else:
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                size = 0
                with source.open(record) as original, os.fdopen(os.open(
                        target, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "wb") as copy:
                    for block in iter(lambda: original.read(1024 * 1024), b""):
                        digest.update(block)
                        copy.write(block)
                        size += len(block)
                assert size == record.file_size and not target.is_symlink()
            writer.writerow([record.filename, kind, record.file_size, record.compress_size, f"{record.CRC:08x}",
                             "" if record.is_dir() else digest.hexdigest(),
                             "%04d-%02d-%02d %02d:%02d:%02d" % record.date_time, record.extra.hex()])
print(json.dumps({"archive": str(archive), "sha256": before, "archive_bytes": archive.stat().st_size,
                  "members": len(records), "files": sum(not r.is_dir() for r in records),
                  "directories": sum(r.is_dir() for r in records), "uncompressed_bytes": total_bytes,
                  "dest_relative_to_phase3": str(destination.relative_to(phase))}, indent=2))
