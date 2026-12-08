"""Search every depot file for known media containers and October priority audio bytes."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
import mmap
from pathlib import Path
import struct
import subprocess
import sys

from integrity import write_json, write_tsv

workspace, depot, phase = (Path(v).resolve() for v in sys.argv[1:])
out = phase / "evidence"
old_root = workspace / "steam-october-original"

def records(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))

priority = records(workspace / "phase2/evidence/labelled-audioclips.tsv")
audio = records(out / "december-all-audio.tsv")
linked = {(r["resource_path"], int(r["resource_offset"], 16)): r for r in audio}
patterns = {
    "FSB5": b"FSB5", "FSB4": b"FSB4", "FSB3": b"FSB3", "RIFF": b"RIFF", "RF64": b"RF64",
    "Ogg": b"OggS", "FLAC": b"fLaC", "FORM": b"FORM", "CAF": b"caff",
    "ID3": b"ID3", "MP4": b"ftyp", "Matroska": bytes.fromhex("1a45dfa3"),
    "FMOD Studio bank": b"FEV\0", "Wwise bank": b"BKHD", "ADX": b"(c)CRI",
    "UnityFS": b"UnityFS\0",
}
anchors = defaultdict(list)
for row in priority:
    path = old_root / row["resource_file"]
    with path.open("rb") as stream:
        stream.seek(int(row["resource_offset"], 16))
        bank = stream.read(int(row["bank_bytes"]))
    assert hashlib.sha256(bank).hexdigest() == row["bank_sha256"]
    pcm = (workspace / "phase3/work/pcm-steam" /
           f"{Path(row['serialized_file']).name}-{row['path_id']}.s16").read_bytes()
    assert hashlib.sha256(pcm).hexdigest() == row["decoded_pcm_sha256"]
    _, _, _, header_size, name_size, _, codec = struct.unpack_from("<4s6I", bank)
    assert codec in (2, 7)
    encoded_size = (len(pcm) if codec == 2 else
                    (int(row["sample_frames"]) + 63) // 64 * 36 * int(row["channels"]))
    frame_start = 60 + header_size + name_size
    frames = bank[frame_start:frame_start+encoded_size]
    for kind, content in (("decoded PCM bytes", pcm), ("encoded frames", frames), ("complete FSB bank", bank)):
        # Two independent interior anchors from each representation.
        for left, right in ((0, len(content)//2), (len(content)//2, len(content))):
            pos = max(range(left, right - 31, 128), key=lambda p: len(set(content[p:p+32])))
            anchors[content[pos:pos+32]].append((row["unity_name"], kind, pos, content))

needles = list(patterns.values()) + list(anchors)
regex = "|".join("".join(f"\\x{b:02x}" for b in item) for item in needles)
command = ["rg", "--json", "--no-config", "--no-unicode", "--no-messages", "-aU", "-j", "4",
           "--hidden", "--no-ignore", "--color", "never", "-e", regex, "."]
by_pattern = {v: k for k, v in patterns.items()}
hits, exact, found, probes = [], set(), set(), []
raw_counts = Counter()
current = None
data = None

def media_info(kind, p):
    tail = data[p:p+64]
    if kind == "FSB5" and len(tail) >= 60:
        version, samples, header, names, size, codec = struct.unpack_from("<6I", tail, 4)
        start = 60 if version == 1 else 64
        if version in (0, 1) and 1 <= samples <= 100000 and samples*8 <= header and 1 <= codec <= 18:
            total = start + header + names + size
            if size and p + total <= len(data):
                return p, total, f"{samples} samples, codec {codec}"
    elif kind == "MP4" and p >= 4:
        brand_size = int.from_bytes(data[p-4:p], "big")
        if 16 <= brand_size <= 512 and brand_size % 4 == 0 and tail[4:8].isalnum():
            begin = p - 4
            cursor = begin + brand_size
            boxes = []
            while cursor + 8 <= len(data):
                size, box = struct.unpack_from(">I4s", data, cursor)
                if box not in (b"moov", b"mdat", b"free", b"wide", b"skip", b"moof", b"mfra", b"sidx", b"uuid") or (
                        size < 8 or cursor + size > len(data)):
                    break
                cursor += size
                boxes.append(box)
            if b"moov" in boxes and b"mdat" in boxes:
                return begin, cursor-begin, "validated top-level MP4 boxes"
    elif kind in ("RIFF", "RF64", "FORM") and len(tail) >= 12:
        form = tail[8:12]
        size = int.from_bytes(tail[4:8], "big" if kind == "FORM" else "little") + 8
        if form in (b"WAVE", b"AVI ", b"AIFF", b"AIFC") and 12 < size <= len(data)-p:
            return p, size, form.decode()
    elif kind == "Ogg" and len(tail) >= 28 and tail[4] == 0 and tail[5] & ~7 == 0 and tail[26]:
        lacing = data[p+27:p+27+tail[26]]
        if len(lacing) == tail[26] and p+27+len(lacing)+sum(lacing) <= len(data):
            if tail[5] & 2 and data[p+27+len(lacing):p+35+len(lacing)].startswith(
                    (b"\x01vorbis", b"OpusHead", b"Speex", b"\x7fFLAC")):
                return p, 0, "recognized audio identification packet"
    elif kind == "FLAC" and len(tail) >= 42 and tail[4] & 127 == 0 and tail[5:8] == b"\x00\x00\x22":
        return p, 0, "plausible STREAMINFO"
    elif kind == "ID3" and len(tail) >= 10 and 2 <= tail[3] <= 4 and max(tail[6:10]) < 128:
        size = sum(byte << (7*(3-i)) for i, byte in enumerate(tail[6:10])) + 10
        if 10 < size < len(data)-p and data[p+size] == 255 and data[p+size+1:p+size+2] and data[p+size+1] & 224 == 224:
            return p, 0, "plausible ID3 and following MPEG sync"
    elif kind == "CAF" and tail[4:12] == b"\x00\x01\x00\x00desc":
        return p, 0, "CAF description header"
    elif kind == "Matroska" and b"\x42\x82" in tail and (b"webm" in tail or b"matroska" in tail):
        return p, 0, "EBML media document type"
    elif kind == "Wwise bank" and len(tail) >= 20:
        size = int.from_bytes(tail[4:8], "little")
        if 8 <= size <= 256 and data[p+size+8:p+size+12] in (b"DIDX", b"HIRC", b"STID", b"DATA"):
            return p, 0, "plausible Wwise chunk sequence"
    elif kind == "FMOD Studio bank" and tail[8:12] in (b"FMT ", b"LIST"):
        return p, 0, "plausible FMOD Studio bank"
    elif kind in ("FSB3", "FSB4") and len(tail) >= 40:
        count, hdr, content = struct.unpack_from("<3I", tail, 4)
        total = (24 if kind == "FSB3" else 48) + hdr + content
        if 1 <= count <= 100000 and hdr >= count*8 and content and p + total <= len(data):
            return p, total, "plausible older FMOD sample bank"
    elif kind == "UnityFS" and tail[8:11] == bytes(3) and 5 <= tail[11] <= 9 and b"\0" in tail[12:24]:
        return p, 0, "plausible Unity bundle header"
    elif kind == "ADX" and p >= 20 and data[p-20:p-18] == b"\x80\0":
        return p, 0, "plausible ADX header"
    return None

# JSON keeps binary matches unambiguous, including embedded line feeds.
raw = subprocess.Popen(command, cwd=depot, stdout=subprocess.PIPE)
import base64
def rg_bytes(value):
    return value["text"].encode() if "text" in value else base64.b64decode(value["bytes"])

for line in raw.stdout:
    event = json.loads(line)
    if event["type"] != "match":
        continue
    entry = event["data"]
    path = rg_bytes(entry["path"]).decode().removeprefix("./")
    if current != path:
        if data is not None:
            data.close()
        with (depot / path).open("rb") as stream:
            data = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
        current = path
    for item in entry["submatches"]:
        match = rg_bytes(item["match"])
        p = entry["absolute_offset"] + item["start"]
        assert data[p:p+len(match)] == match
        if match in anchors:
            for name, mode, anchor, original in anchors[match]:
                start = p-anchor
                if start >= 0 and data[start:start+len(original)] == original:
                    exact.add((name, mode, path, start, len(original), hashlib.sha256(original).hexdigest()))
            continue
        kind = by_pattern[match]
        raw_counts[kind] += 1
        info = media_info(kind, p)
        if not info:
            continue
        start, size, detail = info
        row = linked.get((path, start), {})
        if row:
            assert int(row["bank_bytes"]) == size
            found.add((path, start))
        digest = hashlib.sha256(data[start:start+size]).hexdigest() if size else ""
        if row:
            assert digest == row["bank_sha256"]
        hits.append((path, start, kind, size, detail, digest, row.get("key", "")))
        if not row and size and kind in ("MP4", "RIFF", "RF64", "FORM"):
            target = phase / "work" / f"probe-{len(probes)}.media"
            target.write_bytes(data[start:start+size])
            result = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(target)],
                                    capture_output=True, text=True, check=True)
            streams = json.loads(result.stdout)["streams"]
            probes.append({"resource": path, "offset": hex(start), "sha256": digest,
                           "streams": [{k: s[k] for k in ("codec_type", "codec_name", "duration") if k in s}
                                       for s in streams]})
assert raw.wait() in (0, 1)
assert found == set(linked), (len(found), len(linked))
write_tsv(out / "december-media-container-inventory.tsv",
          "path offset container bytes detail sha256 unity_audio_key".split(),
          ([path, hex(offset), *rest] for path, offset, *rest in sorted(hits)))
write_tsv(out / "priority-raw-pcm-matches.tsv", "october_name representation december_file offset bytes sha256".split(),
          ([name, mode, path, hex(offset), size, digest] for name, mode, path, offset, size, digest in sorted(exact)))
write_json(out / "december-media-coverage.json", {
    "signature_hits_before_validation": dict(raw_counts),
    "validated_or_plausible_containers": dict(Counter(r[2] for r in hits)),
    "linked_fsb5_banks": len(found), "indexed_audioclip_records": len(audio),
    "validated_or_plausible_unlinked": dict(Counter(r[2] for r in hits if not r[-1])),
    "unlinked_media_probes": probes, "priority_byte_matches": len(exact)
})
