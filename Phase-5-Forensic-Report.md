# Phase 5 — December Steam demo comparison

**Addendum · 8 December 2026 · DEEPWARD Demo, app 5140530, Windows depot 5140531**

All **28 ElevenLabs-labelled AudioClip names** documented in the October Steam demo disappeared in December. **Seven** effects retain identical encoded audio frames and decoded PCM under new names, **four** are closely matching modified sounds, and **17** have different audio in the corresponding gameplay roles. All 53 previously documented gameplay references have December counterparts. [Per-clip comparison](phase5/evidence/priority-28-audio-comparison.tsv) · [Gameplay references](phase5/evidence/gameplay-reference-resolved.tsv)

## Build verification

| | October Steam demo | December Steam demo |
|---|---|---|
| Depot manifest | `7052439152766848998` | `6350116813395597530` |
| Manifest creation, UTC | 25 October 2026, 16:49:06 | 6 December 2026, 09:20:34 |
| File count | 82 files and 15 directories | 82 files and 15 directories |
| File bytes | 6,379,871,621 | 6,309,520,654 |

The files matched their cached Steam manifests by path, size and SHA-1. All October file hashes also matched the published SHA-256 baseline. December changed **36 files**, retained **46 byte-identical files** and added or removed no paths. After analysis, both depots passed a second complete path and SHA-256 check. [Build identity](phase5/evidence/build-identity.json) · [October baseline](evidence/sha256-before.txt) · [December baseline](phase5/evidence/december-sha256-before.txt) · [Complete file comparison](phase5/evidence/file-change-inventory.tsv) · [October reread](phase5/evidence/october-after-check.tsv) · [December reread](phase5/evidence/december-after-check.tsv)

## Audio comparison

The comparison covers **442 October and 355 December AudioClips**, all decoded successfully. It compared names, whole FMOD banks, encoded frames, canonical PCM and **156,910 waveform pairs**. There are 305 pairs with matching names and whole banks. Seven more pairs match encoded audio and PCM under new names. The priority speed screen covered **9,940 cross-build pairs** between 0.75× and 1.25×. A December depot-wide signature scan found all 355 indexed FSB5 banks and six unchanged H.264 tutorial videos, each with only a video stream. A separate raw-byte search located the seven identical encoded streams within their December resource files. [October audio inventory](phase3/evidence/steam-all-audio.tsv) · [December audio inventory](phase5/evidence/december-all-audio.tsv) · [Audio summary](phase5/evidence/audio-comparison-summary.json) · [Media coverage](phase5/evidence/december-media-coverage.json) · [Raw byte matches](phase5/evidence/priority-raw-pcm-matches.tsv)

| Classification | Effects | Evidence |
|---|---:|---|
| Renamed with identical audio | 7 | Two cinematic sweeps, two wood footsteps, a creature footstep, Bruno's stomp battle cry and the item-ready cue. The bank hashes changed because eight header bytes changed in each bank. The complete padded audio regions, encoded frames and decoded PCM match. |
| Modified audio | 4 | The four `Short_zombie_dying` effects retain the same gameplay roles and close waveform matches. Correlation was 0.922–0.983 over 81.5–100% of the longer clip. Both builds store these clips as PCM16LE. |
| Replaced | 17 | Four intense zombie screams, nine mutant vocal effects and four mutant claw effects point to different audio in December. The matched gameplay targets had absolute correlations of 0.050–0.268. The speed screen found no strong alternative match with substantial overlap. |

No originally labelled effect retained both its name and its exact audio. Every October effect has a December counterpart in its documented gameplay role, leaving zero effects classed as removed without a counterpart or unresolved. [Per-clip hashes and metrics](phase5/evidence/priority-28-audio-comparison.tsv) · [Exact bank header differences](phase5/evidence/identical-audio-bank-differences.tsv) · [Full waveform matrix](phase5/evidence/audio-waveform-pairs.tsv) · [Priority speed candidates](phase5/evidence/priority-audio-speed-candidates.tsv)

## Gameplay references

The 53 documented pointers matched across 18 gameplay components. Forty-nine keep the same relative field offset. The reverse sweep, stomp battle cry and two claw impact pointers move within the corresponding components. The separate December pointer scan includes all 53 resolved fields. The 544 active-scene route signatures had matching occurrence counts, and the build lists contain the same eight scenes. Native call-site samples show continuity in footstep, taunt and item-ready playback calls, plus a change from a wrapper call to a direct audio playback call in `StompGadget.OnSpawned`. These are static links and call sites. Actual playback depends on runtime conditions. [Resolved references](phase5/evidence/gameplay-reference-resolved.tsv) · [December pointer evidence](phase5/evidence/december-priority-pointer-candidates.tsv) · [Active-scene route counts](phase5/evidence/gameplay-active-scene-route-comparison.tsv) · [Native calls](phase5/evidence/native-audio-call-comparison.tsv)

## Provenance and disclosure

The December marker scan found none of October's ElevenLabs spelling variants and substantiated no new AI provenance marker. The Unity AI Assistant strings remain Unity assembly attributes for editor access. Generic marker substrings did not substantiate a provenance container. Recently indexed localized copies of the official **parent** Steam listing disclose generated placeholder sound effects. The live signed-out parent listings checked on 8 December had no disclosure section, and the demo URLs redirected to the parent. The indexed wording does not identify the 28 effects or either manifest. [Marker counts and offsets](phase5/evidence/ai-provenance-marker-comparison.tsv) · [Unity attribute owners](phase5/evidence/ai-assistant-attribute-comparison.tsv) · [Exact disclosure wording](README.md#december-2026-update) · [Dated source observations](phase5/Steam-Disclosure.md)

## Other changes in the December build

- The texture inventory increased from 1,387 to 1,461 records. New entries include six named character textures with an `_Adjusted` suffix and additional interface artwork. Other changes include creature maps and the R870 shotgun texture set. [Texture comparison](phase5/evidence/texture-comparison.tsv)
- December has none of the 100 October numbered dialogue records by label or exact PCM. Four new named Joseph clips appear. The sampled English localization changes include the block, retry and squad selection labels. [Dialogue audio evidence](phase5/evidence/dialogue-audio-label-evidence.tsv) · [English UI labels](phase5/evidence/localization-line-delta.tsv)
- Project methods increased from 13,482 to 13,723. Selected additions concern blocking and combos. The player DLL remained byte-identical. Both builds use Unity **6000.3.25f1** and Windows x64 **IL2CPP**, with metadata version 39. [Code and texture summary](phase5/evidence/resource-code-summary.json) · [Selected method names](phase5/evidence/metadata-methods-delta.tsv) · [Engine comparison](phase5/evidence/engine-build-comparison.json)

## Scope and review

The waveform comparison can miss heavily processed, rearranged or mixed audio. It covers the packaged Unity audio and the documented media formats and transforms. The evidence identifies changes to delivered assets and static references. It leaves the source of the replacements and the development decisions behind the changes unknown.

Independent review verified all 93 checksums in the supplied evidence bundle, the 28 priority comparisons against both inventories, the seven exact audio hash matches, the waveform comparison records and all 53 gameplay reference records. The publication copy preserves the relevant metadata and numerical evidence. Neither game was run. [Publication audit](phase5/Publication-Review.md) · [Artifact lineage](phase5/source-artifact-lineage.tsv) · [Reproduction](phase5/REPRODUCIBILITY.md)
