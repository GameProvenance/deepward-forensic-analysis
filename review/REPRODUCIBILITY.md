# Reproduce the checks

The public tables can be checked immediately. Recreating the extraction requires lawfully obtained copies of Steam depot manifest **7052439152766848998** and the itch.io archive with the hash in [the original archive checksum](../phase3/evidence/itch-archive-before.sha256). The builds are external inputs.

## Check the review copy

Run from the publication repository root:

```sh
python3 -B tools/review_verify.py .
```

This verifies the publication checksum list, source-artifact lineage entries, original integrity tables and the reported clip and route counts. It makes no network requests and does not open a game file. The checksum list uses the distributed bytes and intentionally excludes itself.

## Rebuild the inventories in private scratch space

Requirements used in the investigation were Python 3.11 or newer, ripgrep, macOS `shasum` and Apple command-line compiler tools. FFmpeg 9.1 and its libavcodec development headers are needed for the full audio decoding steps. The waveform screen uses macOS Accelerate. Use ordinary read-only access to the game files. Keep scratch results private.

Set `REVIEW_DIR` to the absolute directory of this review copy, `STEAM_DEPOT` to the root of the downloaded Steam depot, and `ITCH_ZIP` to the original itch.io ZIP file. Run these commands in a shell on your own machine:

```sh
PUB_SCRATCH="$(mktemp -d)"
mkdir -p "$PUB_SCRATCH"/evidence "$PUB_SCRATCH"/phase2/evidence "$PUB_SCRATCH"/phase3/{work,evidence}
mkdir -p "$PUB_SCRATCH"/phase3/work/itch-metadata

(cd "$STEAM_DEPOT" && shasum -a 256 -c "$REVIEW_DIR/evidence/sha256-before.txt")
cp "$REVIEW_DIR/phase3/evidence/itch-archive-before.sha256" \
  "$PUB_SCRATCH/phase3/evidence/itch-archive-before.sha256"
python3 -B "$REVIEW_DIR/phase3/tools/extract_zip.py" "$ITCH_ZIP" "$PUB_SCRATCH/phase3" \
  > "$PUB_SCRATCH/phase3/evidence/itch-extraction.json"

python3 -B "$REVIEW_DIR/tools/assets.py" "$STEAM_DEPOT" "$PUB_SCRATCH/evidence"
python3 -B "$REVIEW_DIR/tools/il2cpp.py" "$STEAM_DEPOT" "$PUB_SCRATCH/evidence" \
  > "$PUB_SCRATCH/evidence/il2cpp-layout.json"
python3 -B "$REVIEW_DIR/phase3/tools/il2cpp.py" "$PUB_SCRATCH/phase3/work/itch-build" \
  "$PUB_SCRATCH/phase3/work/itch-metadata" > "$PUB_SCRATCH/phase3/work/itch-metadata/il2cpp-layout.json"
python3 -B "$REVIEW_DIR/phase2/tools/code_markers.py" "$PUB_SCRATCH/phase2"
python3 -B "$REVIEW_DIR/phase3/tools/code_markers.py" "$PUB_SCRATCH/phase3" "$PUB_SCRATCH/phase3/work/itch-metadata"
```

The extractor checks the input archive against the published SHA‑256 before reading any member. The probes write private working artifacts, including audio banks, in the scratch tree. `tools/scan.py` and `tools/signatures.py` accept a build root and an output path.

```sh
python3 -B "$REVIEW_DIR/phase2/tools/audio.py" "$STEAM_DEPOT" "$PUB_SCRATCH/phase2" \
  > "$PUB_SCRATCH/phase2/evidence/audio-summary.json"
python3 -B "$REVIEW_DIR/phase2/tools/reachability.py" "$STEAM_DEPOT" "$PUB_SCRATCH/phase2"
python3 -B "$REVIEW_DIR/phase2/tools/settings_routes.py" "$STEAM_DEPOT" "$PUB_SCRATCH/phase2"
python3 -B "$REVIEW_DIR/phase2/tools/summarize_routes.py" "$PUB_SCRATCH/phase2"

cp "$REVIEW_DIR/evidence/inventory.tsv" "$PUB_SCRATCH/evidence/inventory.tsv"
python3 -B "$REVIEW_DIR/phase3/tools/compare_metadata.py" "$PUB_SCRATCH/phase3" \
  "$PUB_SCRATCH/phase3/work/itch-build" "$STEAM_DEPOT" \
  > "$PUB_SCRATCH/phase3/evidence/build-comparison-summary.json"
```

For Steam manifest reconciliation, set `STEAM_MANIFEST` and `STEAM_CONSOLE` to the cached manifest and a console log recording that download. Run the command below from your local shell. Its output can include private paths and belongs in scratch.

```sh
python3 -B "$REVIEW_DIR/phase2/tools/verify_manifest.py" "$STEAM_DEPOT" \
  "$STEAM_MANIFEST" "$STEAM_CONSOLE" "$REVIEW_DIR/evidence/sha256-before.txt" "$PUB_SCRATCH/phase2/evidence"
```

## Reproduce the six native call sites

Use the SHA-256-verified Steam demo depot and the Phase 1 `il2cpp.py` output from the first scratch block. Run the [original native analysis script](../phase2/tools/native_audio_routes.py) on macOS with `xcrun llvm-objdump` available. The final verification used Apple LLVM 21.0.0. The script reads `GameAssembly.dll`, the PE layout JSON and the metadata method index. It uses PE unwind records for function bounds where available. It resolves the Unity wrapper target through code-generation module method pointers indexed by metadata token. Direct branch destinations are matched to method VAs, which can have aliases.

```sh
python3 -B "$REVIEW_DIR/phase2/tools/native_audio_routes.py" "$STEAM_DEPOT" "$PUB_SCRATCH/phase2"
python3 -B - "$REVIEW_DIR/phase2/evidence/native-direct-calls.tsv" \
  "$PUB_SCRATCH/phase2/evidence/native-direct-calls.tsv" <<'PYVERIFY'
import csv
import sys
from collections import Counter

def read_rows(path):
    with open(path, newline="", encoding="utf-8") as stream:
        reader = csv.reader(stream, delimiter="\t")
        return next(reader), list(map(tuple, reader))

header, expected = read_rows(sys.argv[1])
actual_header, actual = read_rows(sys.argv[2])
assert header == actual_header and len(set(expected)) == len(expected) == 6
offset = header.index("callsite_raw_offset")
selected = {row[offset] for row in expected}
assert Counter(row for row in actual if row[offset] in selected) == Counter(expected)
print("All six published native call-site rows match.")
PYVERIFY
```

For a manual check, find each `callsite_va` under its source method in the scratch `native-audio-routes.txt`. Compare the direct instruction's destination to `target_va`. Convert each VA to a raw offset using the containing PE section's raw offset plus the difference between the VA and that section's VA. The table records preferred VAs before relocation and original on-disk byte offsets. These are static call-site observations. Establishing clip reachability also requires the serialized links, and neither check observes playback. Keep the full scratch disassembly private. [Published call-site rows](../phase2/evidence/native-direct-calls.tsv) · [Gameplay joins](EVIDENCE-GUIDE.md#claim-review)

## Decode and compare

Fetch the [public Vorbis setup table at the verified vgmstream commit](https://raw.githubusercontent.com/vgmstream/vgmstream/a77a8e25fd5f05a48980bf499db257c86d85eb48/src/coding/libs/vorbis_codebooks_fsb.h). Check the download before decoding. The decoder separately checks the CRC32 of each used setup packet. Set `FFMPEG_PREFIX` to the local FFmpeg installation prefix with the libavcodec headers and libraries, and ensure its `ffmpeg` command is on PATH. [Decoder reference](../phase3/evidence/decoder-reference.md)

```sh
curl -q --no-netrc --fail --location --silent --show-error \
  'https://raw.githubusercontent.com/vgmstream/vgmstream/a77a8e25fd5f05a48980bf499db257c86d85eb48/src/coding/libs/vorbis_codebooks_fsb.h' \
  -o "$PUB_SCRATCH/phase3/work/vorbis_codebooks_fsb.h" &&
  (cd "$PUB_SCRATCH/phase3/work" &&
    printf '%s  %s\n' 'f1e7a8c46de6babd0ed577bde0a13e8b7dab68dd9fd3082188b78dbc8057e752' vorbis_codebooks_fsb.h | shasum -a 256 -c -)
```

Continue after the checksum reports `OK`.

```sh
cc -O2 -I"$FFMPEG_PREFIX/include" -L"$FFMPEG_PREFIX/lib" \
  "$REVIEW_DIR/phase3/tools/vorbis_decode.c" -lavcodec -lavutil \
  -o "$PUB_SCRATCH/phase3/work/vorbis_decode"
clang++ -std=c++17 -O3 -framework Accelerate "$REVIEW_DIR/phase3/tools/waveform_matches.cpp" \
  -o "$PUB_SCRATCH/phase3/work/waveform_matches"
python3 -B "$REVIEW_DIR/phase3/tools/decode_audio.py" "$PUB_SCRATCH/phase3" \
  "$PUB_SCRATCH/phase3/work/itch-build" "$STEAM_DEPOT" > "$PUB_SCRATCH/phase3/evidence/audio-decode-summary.json"
python3 -B "$REVIEW_DIR/tools/waveform_inputs.py" "$PUB_SCRATCH/phase3"
"$PUB_SCRATCH/phase3/work/waveform_matches" "$PUB_SCRATCH/phase3/work/waveform-input.tsv" \
  > "$PUB_SCRATCH/phase3/work/all-waveform-pairs.tsv"
"$PUB_SCRATCH/phase3/work/waveform_matches" "$PUB_SCRATCH/phase3/work/speed-sweep-input.tsv" speed \
  > "$PUB_SCRATCH/phase3/evidence/labelled-speed-screen.tsv"
python3 -B "$REVIEW_DIR/phase3/tools/summarize_audio.py" "$PUB_SCRATCH/phase3" \
  > "$PUB_SCRATCH/phase3/evidence/audio-comparison-summary.json"
```

Compare PCM equality on digest, rate, channels and frame count. Waveform candidates use a normalised short anchor followed by overlap scoring. Coverage and duration matter as much as a peak score for distinguishing shared clips from generic transients. Public audio tables omit paths to scratch PCM files and never include sample data. The methodology has limited sensitivity to major processing, recombination and certain time or pitch changes. See [validated bank metadata](../phase3/evidence/audio-decode-summary.json), [the quantitative comparison](../phase3/evidence/audio-comparison-summary.json) and [code limitations](EVIDENCE-GUIDE.md#code-and-tool-markers).
