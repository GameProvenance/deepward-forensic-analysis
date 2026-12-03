"""Reread all AudioClip records and preserve the tagged FMOD banks."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from assets import SerializedFile, serialized_paths

root, phase = map(Path, sys.argv[1:])
out = phase / "evidence"
base = root / "DEEPWARD_Demo_Data"
old = phase.parent / "evidence" / "tagged-audio.tsv"
with old.open() as stream:
    phase1 = {r["name"]: r for r in csv.DictReader(stream, delimiter="\t")}

naming = re.compile(r"(?P<tag>_(?:eleven[ _-]*labs|elven[ _-]*labs))$", re.I)
vendor = re.compile(r"eleven[ _.-]*(?:labs?|lab(?:s)?\.io)|elven[ _.-]*labs|11[._ -](?:ai|labs)|"
                    r"freesound|soundly|boom[ _.-]*library|splice(?:\.com)?|sounddogs|pixabay|"
                    r"sound[ _.-]*ideas|pro[ _.-]*sound[ _.-]*effects|artlist|audiokinetic|"
                    r"stable[ _.-]*audio|audioldm|audio[ _.-]*craft|audio[ _.-]*gen|"
                    r"voice[ _.-]*clone|suno(?:[ _.-]*ai)?|udio\.com|resemble\.ai|"
                    r"play\.ht|murf\.ai|coqui|openai|text[ _.-]*to[ _.-]*speech|"
                    r"text[ _.-]*to[ _.-]*sound|synthetic|generat(?:ed|ive)[ _.-]*(?:audio|sound|voice)|"
                    r"(^|[_ -])AI([_ -]|$)|^sfx_.+_[0-9]{8}_[0-9]{6}$", re.I)
related = re.compile(r"^(?:monster|short_zombie_dying|powerful_zombie_scream|footstep_wood|"
                      r"cinematic.*woo?sh|cinmatic.*woo?sh|deep_ui_notification|back_v\d+)", re.I)
marker = re.compile(rb"<\?xpacket|<x:xmpmeta|urn:c2pa:|elevenlabs|eleven_labs|elvenlabs|"
                    rb"api\.elevenlabs\.io|stable audio|audioldm|Suno AI|freesound\.org|"
                    rb"ID3[\x02-\x04]\x00[\x00\x20\x40\x80]|(?:BWF|bext)\x00|"
                    rb"https?://[a-z0-9.\-]+", re.I)

rates = (4000, 8000, 11000, 11025, 16000, 22050, 24000, 32000, 44100, 48000, 96000)
codecs = {2: "PCM16LE", 7: "IMA ADPCM", 15: "Vorbis"}
step_table = (
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31,
    34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143,
    157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544,
    598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707,
    1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358,
    5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289,
    16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767,
)
step_changes = (-1, -1, -1, -1, 2, 4, 6, 8)

def fmod_mono_ima(data, frames):
    assert frames % 64 == 0 and len(data) >= frames // 64 * 36
    result = []
    for offset in range(0, frames // 64 * 36, 36):
        value, step_index, _ = struct.unpack_from("<hBB", data, offset)
        assert step_index <= 88
        result.append(value)
        for i in range(63):
            nibble = (data[offset + 4 + i // 2] >> (4 * (i % 2))) & 15
            step = step_table[step_index]
            amount = ((nibble & 7) * 2 + 1) * step >> 3
            value = max(-32768, min(32767, value + (-amount if nibble & 8 else amount)))
            result.append(value)
            step_index = max(0, min(88, step_index + step_changes[nibble & 7]))
    return struct.pack(f"<{frames}h", *result)

def bank_info(bank, channels, hz):
    magic, version, streams, headers, names, length, codec, _, flags = struct.unpack_from("<4s8I", bank)
    assert magic == b"FSB5" and version == 1 and streams == 1
    start = 60 + headers + names
    assert start + length == len(bank)
    mode, = struct.unpack_from("<Q", bank, 60)
    samples = mode >> 34
    assert ((mode >> 7) & 0x07ffffff) == 0
    fsb_channels = (1, 2, 6, 8)[(mode >> 5) & 3]
    rate_index = (mode >> 1) & 15
    fsb_hz = rates[rate_index] if rate_index < len(rates) else None
    pos = 68
    chunk_types = []
    extended = mode & 1
    while extended:
        packed, = struct.unpack_from("<I", bank, pos)
        kind, length = packed >> 25, (packed >> 1) & 0xffffff
        payload = bank[pos+4:pos+4+length]
        if kind == 1:
            fsb_channels = payload[0]
        if kind == 2:
            fsb_hz, = struct.unpack("<I", payload)
        chunk_types.append(f"{kind}:{length}")
        pos += 4 + length
        extended = packed & 1
    assert pos <= 60 + headers and not any(bank[pos:60 + headers])
    assert fsb_hz == hz and fsb_channels == channels
    bank_name = ""
    if names:
        index, = struct.unpack_from("<I", bank, 60 + headers)
        origin = 60 + headers + index
        assert origin < start
        bank_name = bank[origin:bank.index(b"\0", origin, start)].decode(errors="replace")
    return start, samples, codec, flags, bank_name, ",".join(chunk_types), names

def digest(data):
    return hashlib.sha256(data).hexdigest()

def save_tsv(filename, rows):
    with (out / filename).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

resources = {}
rows = []
hits = []
payload_hits = []
duplicate_files = defaultdict(list)
duplicate_pcm = defaultdict(list)
for path in serialized_paths(base):
    container = SerializedFile(path)
    for obj in container.in_order:
        if obj.classid != 83:
            continue
        r = container.reader(obj)
        name = r.string()
        load, channels, hz, bits, duration = r.read("iiiif")
        tracker, _, subsound, preload, background, legacy3d = r.read("?3sI???x")
        source = r.string()
        offset, size, format_id = r.read("QQi")
        assert r.position == r.limit
        resource = base / source
        assert resource.is_file() and source != ""
        if source not in resources:
            with resource.open("rb") as stream:
                resources[source] = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
        bank = resources[source][offset:offset + size]
        assert len(bank) == size
        start, frames, codec, flags, bank_name, chunks, name_size = bank_info(bank, channels, hz)
        sha = digest(bank)
        raw_audio = bank[start:]
        pcm = b""
        if codec == 2:
            assert flags & 1 == 0 and bits == 16 and len(raw_audio) >= frames * channels * 2
            pcm = raw_audio[:frames * channels * 2]
        key = f"{path.name}:{obj.pathid}:{name}"
        duplicate_files[sha].append(key)
        if pcm:
            duplicate_pcm[digest(pcm)].append(key)
        named_hit = naming.search(name)
        category = ("labelled" if named_hit else "provider_or_provenance_term" if vendor.search(name)
                    else "related_family_name" if related.search(name) else "")
        row = {"unity_name": name, "provenance_suffix": named_hit.group("tag") if named_hit else "",
               "serialized_file": str(path.relative_to(root)), "path_id": obj.pathid,
               "object_offset": hex(obj.offset), "resource_file": str(resource.relative_to(root)),
               "resource_offset": hex(offset), "bank_bytes": size, "bank_sha256": sha,
               "unity_length_raw_s": repr(duration), "sample_derived_duration_s": f"{frames / hz:.9f}",
               "sample_frames": frames, "sample_rate": hz, "channels": channels,
               "unity_bits_per_sample": bits, "unity_compression_id": format_id,
               "fsb_codec_id": hex(codec), "fsb_codec": codecs.get(codec, "unmapped"),
               "fsb_flags": hex(flags), "fsb_name_table_bytes": name_size, "fsb_name": bank_name,
               "fsb_extra_chunk_types_sizes": chunks, "load_type": load, "subsound_index": subsound,
               "tracker_format": tracker, "preload_audio": preload, "load_in_background": background,
               "legacy_3d": legacy3d, "scan_category": category, "decoded_pcm_sha256": "",
               "original_fsb_copy": "", "derived_wav_copy": ""}
        for match in marker.finditer(bank):
            region = "bank_header_or_names" if match.start() < start else "audio_sample_region"
            payload_hits.append([key, source, hex(offset + match.start()), hex(match.start()), region,
                                 repr(match.group()), bank[max(0, match.start()-12):match.end()+12].hex(" ")])
        if named_hit:
            assert re.fullmatch(r"[A-Za-z0-9_ -]+", name) and phase1[name]["payload_sha256"] == sha
            fsb = phase / "audio" / "fsb" / (name + ".fsb")
            wav = phase / "audio" / "wav" / (name + ".wav")
            fsb.write_bytes(bank)
            if codec == 7:
                assert channels == 1
                pcm = fmod_mono_ima(raw_audio, frames)
            assert len(pcm) == frames * channels * 2
            with wave.open(str(wav), "wb") as output:
                output.setparams((channels, 2, hz, frames, "NONE", "not compressed"))
                output.writeframes(pcm)
            row["decoded_pcm_sha256"] = digest(pcm)
            row["original_fsb_copy"] = str(fsb.relative_to(phase))
            row["derived_wav_copy"] = str(wav.relative_to(phase))
        rows.append(row)
        if category:
            hits.append(row)

assert len(rows) == 442
tags = [row for row in rows if row["scan_category"] == "labelled"]
assert {row["unity_name"] for row in tags} == set(phase1)
save_tsv("all-audioclips.tsv", rows)
save_tsv("labelled-audioclips.tsv", tags)
save_tsv("audio-name-triage.tsv", hits)
with (out / "audio-payload-marker-hits.tsv").open("w", newline="") as stream:
    writer = csv.writer(stream, delimiter="\t")
    writer.writerow("clip resource absolute_byte_offset bank_relative_offset region marker context_hex".split())
    writer.writerows(payload_hits)
print(json.dumps({"all_clips": len(rows), "labelled_clips": len(tags),
                  "name_classification": dict(Counter(r["scan_category"] or "no_match" for r in rows)),
                  "labelled_suffixes": dict(Counter(r["provenance_suffix"] for r in tags)),
                  "bank_codecs": dict(Counter(r["fsb_codec"] for r in rows)),
                  "bank_name_table_counts": dict(Counter(r["fsb_name_table_bytes"] for r in rows)),
                  "duplicate_full_bank_groups": [keys for keys in duplicate_files.values() if len(keys) > 1],
                  "duplicate_pcm_sample_groups": [keys for keys in duplicate_pcm.values() if len(keys) > 1],
                  "payload_marker_candidates": len(payload_hits)}, indent=2))
