"""Check exact embedded media/provenance signatures and validate PNG candidates."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import mmap
from pathlib import Path
import struct
import sys
import zlib

root = Path(sys.argv[1])
output = Path(sys.argv[2])
needles = {
    "PNG": b"\x89PNG\r\n\x1a\n",
    "JPEG_JFIF": b"\xff\xd8\xff\xe0\x00\x10JFIF\x00",
    "JPEG_EXIF": b"Exif\0\0",
    "WEBP": b"WEBPVP8",
    "XMP": b"http://ns.adobe.com/xap/1.0/",
    "C2PA_JUMBF_UUID": bytes.fromhex("6332706100110010800000aa00389b71"),
    "C2PA_LABEL": b"urn:c2pa:",
    "PS_DOCUMENT_V1": b"8BPS\0\x01\0\0\0\0\0\0",
    "PS_DOCUMENT_V2": b"8BPS\0\x02\0\0\0\0\0\0",
    "GGUF": b"GGUF",
    "ZIP_LOCAL": b"PK\x03\x04",
    "UNITY_BUNDLE": b"UnityFS\0",
    "CFB": bytes.fromhex("d0cf11e0a1b11ae1"),
    "ID3v2": b"ID3\x03\x00",
}

def inspect_png(blob, offset):
    pos = offset + 8
    chunks = []
    while pos + 12 <= len(blob):
        length, code = struct.unpack_from(">I4s", blob, pos)
        stop = pos + 8 + length
        if length > 64 * 1024 * 1024 or stop + 4 > len(blob) or not code.isalpha():
            return None
        if not chunks and (code != b"IHDR" or length != 13):
            return None
        crc = zlib.crc32(blob[pos + 4:stop])
        if crc != int.from_bytes(blob[stop:stop + 4], "big"):
            return None
        chunks.append(code.decode("ascii"))
        pos = stop + 4
        if code == b"IEND":
            return chunks if length == 0 and "IDAT" in chunks else None
    return None

def scan_path(path):
    rows = []
    with path.open("rb") as stream:
        with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as blob:
            for name, signature in needles.items():
                start = blob.find(signature)
                while start >= 0:
                    context = blob[max(0, start - 12):start + 28].hex(" ")
                    result = None
                    if name == "PNG":
                        result = inspect_png(blob, start)
                    if name == "GGUF" and start + 8 <= len(blob):
                        result = {"version_field": int.from_bytes(blob[start + 4:start + 8], "little")}
                    if name == "ZIP_LOCAL" and start + 30 <= len(blob):
                        version, flags, method = struct.unpack_from("<HHH", blob, start + 4)
                        name_len, extra_len = struct.unpack_from("<HH", blob, start + 26)
                        if 10 <= version <= 63 and method in (0, 8, 9, 12, 14, 93, 95, 98) and 0 < name_len < 1024:
                            filename = blob[start + 30:start + 30 + name_len]
                            if filename.isascii() and all(32 <= byte <= 126 for byte in filename):
                                result = {"candidate_entry_name": filename.decode(), "flags": flags,
                                          "method": method, "extra_length": extra_len}
                    rows.append([str(path.relative_to(root)), hex(start), name, context, result])
                    start = blob.find(signature, start + 1)
    return rows

paths = sorted(path for path in root.rglob("*") if path.is_file() and path.stat().st_size)
count = Counter()
with output.open("w") as stream, ThreadPoolExecutor(max_workers=3) as pool:
    for rows in pool.map(scan_path, paths):
        for row in rows:
            count[row[2]] += 1
            print(json.dumps(row), file=stream)
print(json.dumps(count, sort_keys=True))
