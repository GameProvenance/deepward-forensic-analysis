"""Inventory and decode every AudioClip in the two shipped builds."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import csv
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import subprocess
import sys
import zlib

from assets import SerializedFile, serialized_paths

phase, itch_root, steam_root = map(Path, sys.argv[1:])
output = phase / "evidence"
dictionary = (phase / "work" / "vorbis_codebooks_fsb.h").read_text()
header_re = re.compile(r"static const uint8_t vcb_([0-9a-f]{8})\[\] = \{(.*?)\};", re.S)
codebooks = {int(key, 16): bytes(int(x, 16) for x in re.findall(r"0x([a-f0-9]{2})", body))
             for key, body in header_re.findall(dictionary)}
assert len(codebooks) >= 100
decoder = phase / "work" / "vorbis_decode"
rates = [4000, 8000, 11000, 11025, 16000, 22050, 24000, 32000, 44100, 48000, 96000]
names = re.compile(r"eleven[ _.-]*(?:labs?|lab(?:s)?\.io)|elven[ _.-]*labs|11[._ -](?:ai|labs)|"
                   r"stable[ _.-]*audio|audioldm|audiocraft|audio[ _.-]*gen|suno[ _.-]*ai|udio\.com|"
                   r"resemble\.ai|play\.ht|murf\.ai|coqui|openai|synthetic|generat(?:ed|ive)[ _.-]*(?:audio|sound|voice)|"
                   r"(^|[_ -])AI([_ -]|$)|^sfx_.+_[0-9]{8}_[0-9]{6}$", re.I)
provenance = re.compile(rb"<\?xpacket|<x:xmpmeta|urn:c2pa:|eleven[ _.-]*labs|elven[ _.-]*labs|"
                        rb"stable audio|audioldm|Suno AI|freesound\.org|"
                        rb"ID3[\x02-\x04]\x00[\x00\x20\x40\x80]|https?://[a-z0-9.\-]+", re.I)

def digest(content):
    return hashlib.sha256(content).hexdigest()

def fsb_details(bank, hz, channels):
    magic, version, count, headers, names_size, data_size, codec, zero, flags = struct.unpack_from("<4s8I", bank)
    assert (magic, version, count) == (b"FSB5", 1, 1)
    data_start = 60 + headers + names_size
    assert data_start + data_size == len(bank)
    mode, = struct.unpack_from("<Q", bank, 60)
    frames = mode >> 34
    assert ((mode >> 7) & 0x7ffffff) == 0
    rate_index = (mode >> 1) & 15
    nominal_hz = rates[rate_index] if rate_index < len(rates) else None
    nominal_channels = [1, 2, 6, 8][(mode >> 5) & 3]
    pos, extended = 68, mode & 1
    setup_id = None
    chunks = []
    while extended:
        packed, = struct.unpack_from("<I", bank, pos)
        kind, size = packed >> 25, (packed >> 1) & 0xffffff
        extended = packed & 1
        pos += 4
        assert pos + size <= 60 + headers
        extras = bank[pos:pos+size]
        if kind == 1:
            nominal_channels = extras[0]
        if kind == 2:
            nominal_hz, = struct.unpack("<I", extras)
        if kind == 11:
            setup_id, = struct.unpack_from("<I", extras)
        pos += size
        chunks.append(f"{kind}:{size}")
    assert nominal_hz == hz and nominal_channels == channels
    bank_name = ""
    if names_size:
        name_start, = struct.unpack_from("<I", bank, 60 + headers)
        name_start += 60 + headers
        assert name_start < data_start
        bank_name = bank[name_start:bank.index(b"\0", name_start, data_start)].decode(errors="replace")
    return data_start, frames, codec, flags, setup_id, chunks, bank_name, names_size

def vorbis(audio, setup_id, channels, hz):
    setup = codebooks[setup_id]
    assert zlib.crc32(setup) == setup_id and setup.startswith(b"\x05vorbis")
    identity = struct.pack("<7sIBIiiiBB", b"\x01vorbis", 0, channels, hz, 0, 0, 0, 0xb8, 1)
    comment = b"\x03vorbis" + struct.pack("<IIB", 0, 0, 1)
    assert max(len(identity), len(comment)) < 255
    extradata = bytes([2, len(identity), len(comment)]) + identity + comment + setup
    pos = 0
    parts = [struct.pack("<II", channels, len(extradata)), extradata]
    encoded = bytearray()
    while pos + 2 <= len(audio):
        size, = struct.unpack_from("<H", audio, pos)
        if size in (0, 0xffff):
            break
        start = pos + 2
        end = start + size
        assert end <= len(audio)
        parts.extend((struct.pack("<I", size), audio[start:end]))
        encoded.extend(audio[pos:end])
        pos = end
    assert len(parts) > 3
    samples = subprocess.run([str(decoder)], input=b"".join(parts), check=True,
                             capture_output=True).stdout
    return samples, bytes(encoded)

def xbox_ima(audio, frames, channels, hz):
    assert channels in (1, 2)
    required = (frames + 63) // 64 * 36 * channels
    assert required <= len(audio)
    encoded = audio[:required]
    fmt = struct.pack("<HHIIHHHH", 0x69, channels, hz, hz * 36 * channels // 64, 36 * channels, 4, 2, 64)
    sections = b"fmt " + struct.pack("<I", len(fmt)) + fmt
    sections += b"fact" + struct.pack("<II", 4, frames)
    sections += b"data" + struct.pack("<I", len(encoded)) + encoded
    wav = b"RIFF" + struct.pack("<I", len(sections) + 4) + b"WAVE" + sections
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "wav", "-i", "pipe:0",
                          "-f", "s16le", "pipe:1"], input=wav, check=True, capture_output=True).stdout
    return pcm, encoded

def inventory_audio(build, root):
    folder = phase / "work" / ("pcm-" + build)
    folder.mkdir(exist_ok=True)
    data_path = next(root.glob("DEEPWARD*_Data"))
    records = []
    resources = {}
    for path in serialized_paths(data_path):
        container = SerializedFile(path)
        for obj in container.in_order:
            if obj.classid != 83:
                continue
            r = container.reader(obj)
            name = r.string()
            load, channels, hz, bits, seconds = r.read("iiiif")
            tracker, _, subsound, preload, background, legacy3d = r.read("?3sI???x")
            source = r.string()
            resource_offset, size, compression = r.read("QQi")
            assert r.position == r.limit and size > 0 and hz > 0 and channels > 0 and subsound == 0
            if source not in resources:
                with (data_path / source).open("rb") as stream:
                    resources[source] = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
            records.append((name, path, obj, source, resource_offset, size, compression, hz, channels,
                            seconds, load, bits, tracker, preload, background, legacy3d))
    def handle(item):
        name, path, obj, source, offset, size, compression, hz, channels, seconds, load, bits, tracker, preload, background, legacy3d = item
        bank = resources[source][offset:offset+size]
        assert len(bank) == size
        start, frames, codec, flags, setup_id, chunks, bank_name, name_size = fsb_details(bank, hz, channels)
        assert abs(frames / hz - seconds) < 0.001
        payload = bank[start:]
        key = f"{path.name}:{obj.pathid}"
        pcm = None
        encoded = payload
        error = ""
        try:
            if codec == 2:
                assert flags & 1 == 0
                pcm = encoded = payload[:frames * channels * 2]
            elif codec == 7:
                pcm, encoded = xbox_ima(payload, frames, channels, hz)
            elif codec == 15:
                pcm, encoded = vorbis(payload, setup_id, channels, hz)
            else:
                raise ValueError(f"unhandled codec {codec}")
        except (KeyError, ValueError, subprocess.CalledProcessError) as exc:
            error = f"{type(exc).__name__}: {exc}"
        actual_frames = len(pcm) // (channels * 2) if pcm is not None else None
        canonical = pcm[:frames * channels * 2] if pcm is not None else None
        name_on_disk = f"{path.name}-{obj.pathid}.s16"
        if canonical is not None:
            (folder / name_on_disk).write_bytes(canonical)
        markers = [{"raw_offset": hex(offset + match.start()), "span": repr(match.group()),
                    "in_bank_header": match.start() < start} for match in provenance.finditer(bank)]
        return {"build": build, "key": key, "unity_name": name, "object_path": str(path.relative_to(root)),
                "path_id": obj.pathid, "object_offset": hex(obj.offset),
                "resource_path": str((data_path / source).relative_to(root)), "resource_offset": hex(offset),
                "bank_bytes": size, "bank_sha256": digest(bank), "codec": {2:"PCM16LE",7:"IMA ADPCM",15:"Vorbis"}.get(codec, str(codec)),
                "codec_id": codec, "unity_codec_id": compression, "bank_audio_region_sha256": digest(payload),
                "encoded_frames_sha256": digest(encoded), "vorbis_setup_id": hex(setup_id) if setup_id is not None else "",
                "extra_chunks": ",".join(chunks), "bank_name": bank_name, "bank_name_table_size": name_size,
                "unity_bits": bits, "fsb_frames": frames, "decode_frames_before_trim": actual_frames,
                "pcm_frames": len(canonical)//(channels*2) if canonical is not None else None,
                "rate": hz, "channels": channels, "duration_s": f"{frames/hz:.9f}",
                "pcm_s16le_sha256": digest(canonical) if canonical is not None else "",
                "local_pcm_name": name_on_disk if canonical is not None else "", "decode_error": error,
                "load_type":load, "tracker":tracker,"preload":preload, "background":background, "legacy_3d":legacy3d,
                "name_provenance_candidate": names.search(name)[0] if names.search(name) else "",
                "raw_marker_candidates": json.dumps(markers)}
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(handle, records))
    with (output / f"{build}-all-audio.tsv").open("w", newline="") as stream:
        write = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t")
        write.writeheader()
        write.writerows(rows)
    for resource in resources.values():
        resource.close()
    return {"clips": len(rows), "decoded": sum(not r["decode_error"] for r in rows),
            "codecs": dict(Counter(r["codec"] for r in rows)),
            "vorbis_setup_ids": dict(Counter(r["vorbis_setup_id"] for r in rows if r["vorbis_setup_id"])),
            "decode_errors": [[r["unity_name"],r["decode_error"]] for r in rows if r["decode_error"]],
            "decoded_short": [[r["key"], r["codec"], r["fsb_frames"],r["pcm_frames"]]
                              for r in rows if r["pcm_frames"] is not None and r["pcm_frames"] < r["fsb_frames"]],
            "name_provenance_candidates": [[r["key"], r["unity_name"], r["name_provenance_candidate"]]
                                           for r in rows if r["name_provenance_candidate"]],
            "raw_marker_clips": sum(r["raw_marker_candidates"] != "[]" for r in rows)}

summary = {label: inventory_audio(label, root) for label, root in [("itch", itch_root), ("steam", steam_root)]}
print(json.dumps(summary, indent=2))
