# Reproduce Phase 5

## Verify the publication files

Run the following commands from the repository root. The first verifies the full publication checksum list and the prior reports' evidence. The second checks the Phase 5 lineage hashes, both depot inventories and rereads, all 28 comparison rows against both audio inventories, seven exact matches, the complete waveform matrix and all 53 gameplay references. These checks use text files only.

```sh
python3 -B tools/review_verify.py .
python3 -B phase5/tools/verify_publication.py .
```

The reviewed archive's SHA-256 identifies the private evidence bundle that the independent reviewer received. The lineage table records which members were carried into the public copy and which fields or records were omitted or aliased. The existing repository provides the original October baseline and audio inventory. [Reviewed archive identity](reviewed-archive.json) · [Phase 5 lineage](source-artifact-lineage.tsv) · [Publication checksums](../SHA256SUMS.txt)

## Recreate the comparison in scratch space

Use lawfully obtained copies of Steam demo depot **5140531** for manifests **7052439152766848998** and **6350116813395597530**. Set `STEAM_OCTOBER` and `STEAM_DECEMBER` to the corresponding absolute depot directories. Set `STEAM_MANIFEST_CACHE` and `STEAM_CONSOLE_LOG` to the local cached manifest directory and a Steam console log with the December download completion. Full identity verification uses the manifest hashes and the download log. For a file-byte check without the log, run `shasum -a 256 -c` with the appropriate published list from each depot root. [October SHA-256](../evidence/sha256-before.txt) · [December SHA-256](evidence/december-sha256-before.txt)

Use the pinned Vorbis setup table and compiler prerequisites from the [existing decoder instructions](../review/REPRODUCIBILITY.md#decode-and-compare). Set `VORBIS_CODEBOOK` to the downloaded file and `FFMPEG_PREFIX` to the FFmpeg installation with development headers. The Phase 5 run used Python 3.15.2, FFmpeg 9.1 and libavcodec 63.24.100. The full waveform screen uses Apple's Accelerate framework. Code and provenance checks also use ripgrep, ffprobe and Apple LLVM's static disassembler.

The commands below recreate the analysis in a temporary directory. They produce decoded PCM and other private outputs there. The two game directories are inputs to read-only analysis tools.

```bash
set -e
pub="$PWD"
scratch="$(mktemp -d)"
printf 'Phase 5 scratch directory %s\n' "$scratch"
mkdir -p "$scratch"/{evidence,phase2/evidence,phase2/audio/fsb,phase2/audio/wav}
mkdir -p "$scratch"/{phase3/evidence,phase3/work,phase5/evidence,phase5/work/december-assets}
mkdir -p "$scratch"/phase5/work/{december-metadata,native-run/evidence,native-run/output/evidence}

cp -R "$pub/tools" "$scratch/tools"
for phase in phase2 phase3 phase5; do
  cp -R "$pub/$phase/tools" "$scratch/$phase/tools"
done
cp "$pub/evidence/sha256-before.txt" "$scratch/evidence/"
ln -s "$STEAM_OCTOBER" "$scratch/steam-october-original"
cp "$VORBIS_CODEBOOK" "$scratch/phase3/work/vorbis_codebooks_fsb.h"
cd "$scratch"
printf '%s  %s\n' 'f1e7a8c46de6babd0ed577bde0a13e8b7dab68dd9fd3082188b78dbc8057e752' \
  phase3/work/vorbis_codebooks_fsb.h | shasum -a 256 -c -
cc -O2 -I"$FFMPEG_PREFIX/include" -L"$FFMPEG_PREFIX/lib" \
  phase3/tools/vorbis_decode.c -lavcodec -lavutil -o phase3/work/vorbis_decode
clang++ -std=c++17 -O3 -framework Accelerate phase3/tools/waveform_matches.cpp \
  -o phase3/work/waveform_matches

python3 -B phase5/tools/integrity.py verify --october "$STEAM_OCTOBER" \
  --december "$STEAM_DECEMBER" --out phase5/evidence --cache "$STEAM_MANIFEST_CACHE" \
  --console "$STEAM_CONSOLE_LOG" --baseline evidence/sha256-before.txt

python3 -B tools/assets.py "$STEAM_OCTOBER" evidence
python3 -B tools/il2cpp.py "$STEAM_OCTOBER" evidence > evidence/il2cpp-layout.json
python3 -B tools/scan.py "$STEAM_OCTOBER" evidence/indicator-hits.jsonl
python3 -B phase2/tools/audio.py "$STEAM_OCTOBER" phase2 > phase2/evidence/audio-summary.json
python3 -B phase2/tools/reachability.py "$STEAM_OCTOBER" phase2
python3 -B phase2/tools/settings_routes.py "$STEAM_OCTOBER" phase2
python3 -B phase2/tools/native_audio_routes.py "$STEAM_OCTOBER" phase2
python3 -B phase5/tools/decode.py "$scratch" "$STEAM_OCTOBER" "$scratch/phase3" steam \
  > phase3/evidence/october-audio-decode-summary.json

python3 -B phase3/tools/assets.py "$STEAM_DECEMBER" phase5/work/december-assets
python3 -B phase3/tools/il2cpp.py "$STEAM_DECEMBER" phase5/work/december-metadata \
  > phase5/work/december-metadata/il2cpp-layout.json
python3 -B phase5/tools/decode.py "$scratch" "$STEAM_DECEMBER" "$scratch/phase5" \
  > phase5/evidence/december-audio-decode-summary.json
python3 -B phase5/tools/wave_input.py "$scratch"
phase3/work/waveform_matches phase5/work/waveform-input.tsv > phase5/work/all-waveform-pairs.tsv
phase3/work/waveform_matches phase5/work/priority-speed-input.tsv speed > phase5/work/priority-speed-pairs.tsv

python3 -B phase5/tools/references.py "$scratch" "$STEAM_DECEMBER" "$scratch/phase5" \
  > phase5/evidence/gameplay-reference-summary.json
python3 -B phase2/tools/reachability.py "$STEAM_DECEMBER" phase5/work/route-run/output
python3 -B phase2/tools/settings_routes.py "$STEAM_DECEMBER" phase5/work/route-run/output
cp phase5/work/december-metadata/{il2cpp-layout.json,methods.tsv} phase5/work/native-run/evidence/
python3 -B phase2/tools/native_audio_routes.py "$STEAM_DECEMBER" phase5/work/native-run/output

python3 -B phase5/tools/compare_audio.py "$scratch"
python3 -B phase5/tools/global_refs.py "$scratch" "$STEAM_DECEMBER" "$scratch/phase5"
python3 -B phase5/tools/media.py "$scratch" "$STEAM_DECEMBER" "$scratch/phase5"
python3 -B phase5/tools/resources.py "$scratch" "$STEAM_DECEMBER" "$scratch/phase5"
python3 -B tools/scan.py "$STEAM_DECEMBER" phase5/evidence/december-indicator-hits.jsonl
python3 -B tools/signatures.py "$STEAM_DECEMBER" phase5/evidence/december-media-signatures.jsonl
python3 -B phase5/tools/compare_metadata_evidence.py "$scratch" "$STEAM_DECEMBER" "$scratch/phase5"
python3 -B phase5/tools/finish_evidence.py "$scratch" "$STEAM_DECEMBER" "$scratch/phase5"
python3 -B phase5/tools/integrity.py reread --october "$STEAM_OCTOBER" \
  --december "$STEAM_DECEMBER" --out phase5/evidence
```

Match PCM using the SHA-256, sample rate, channels and frame count. Match encoded frames with those stream parameters plus codec and setup packet where applicable. The exact-bank hash covers the header and any padding. The waveform scores use a 2 kHz signal, a high-energy alignment window and overlap correlation. The speed screen tests a bounded linear speed range and keeps results of magnitude at least 0.55. The four modified effects scored at least 0.90 over at least 80% of the longer clip at nominal speed. Compiler and decoder versions can affect the last reported digit or, for PCM, the digest. The verified October hashes and 312 exact-PCM positive controls provide cross-checks.

Use the lineage table when comparing generated outputs with the public copy. The public pointer-table projection keeps the 53 scoped game-script candidates, and the scene table uses the prior public path alias. One method table retains selected symbol names and the native evidence preserves four playback call coordinates per build. Full disassembly and raw string dumps stay in scratch.
