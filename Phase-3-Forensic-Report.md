# DEEPWARD Phase 3 comparative forensic report

**Investigation date:** 3 December 2026. **Scope:** July itch.io Windows beta 0.1.3-beta and October Steam demo manifest 7052439152766848998.

## Findings

**None of the 28 ElevenLabs-labelled Steam effects had an identifiable counterpart in the July beta.** There were no exact name, bank, encoded sample stream or decoded PCM matches for the 28. The waveform screening also produced no convincing modified counterpart. The results support their presence in the later Steam depot and their absence as identifiable assets in this July archive. Substantially transformed shared source material remains possible. The comparison **did not establish that the itch.io disclosure was inaccurate**. [Per-asset results](phase3/evidence/per-asset-comparison.tsv) · [Candidate scores for all 28 labels](phase3/evidence/labelled-best-waveform-candidates.tsv) · [Speed screen](phase3/evidence/labelled-speed-screen.tsv)

## Archive, version and dating

The supplied itch.io archive `deepward-win-64.zip` is 2,017,492,238 bytes and has SHA‑256 `921f5a5925d9ea602d357493c23c8484d38ca6817a7f220dd8fe0e363406d244`. The original archive passed a reread. Its 70 regular files and 13 directories were safely extracted in a separate workspace, and all regular files matched their extraction hashes. All 82 Steam files matched the prior baseline. [Original ZIP checksum](phase3/evidence/itch-archive-before.sha256) · [Extraction inventory](phase3/evidence/itch-extracted-inventory.tsv) · [Reread of extracted files](phase3/evidence/itch-extracted-sha256-check.tsv) · [Steam reread](phase3/evidence/steam-integrity-phase3.txt)

| Evidence | Itch.io beta | Steam demo |
|---|---|---|
| Unity and backend | 6000.3.18f1, Windows x64, IL2CPP v39 | 6000.3.25f1, Windows x64, IL2CPP v39 |
| Build GUID | `9222e3dd8d524af1aa9f9232bdccbe89` | `c370f89e0efe464a8a422968bbb01d05` |
| GameAssembly PE field | 24 July 2026, 19:59:57 UTC | 25 October 2026, 15:34:22 UTC |
| Reference date | Publisher's itch.io listing shows 24 July 2026 at 20:35 UTC | Cached Steam manifest records 25 October 2026 at 16:49:06 UTC |

The July PlayerSettings object in `DEEPWARD_Beta_Data/globalgamemanagers`, PathID 1, contains `v0.1.3` at `0x848`. The bundled README still starts with `DEEPWARD Beta v0.1.0`. Sampled ZIP member times cluster around 20:36–20:37 UTC. The member and PE timestamps are mutable, and the listing provides no public file checksum. The in-build version, packaging records and date support identification of the supplied archive. [Build identity and dates](phase3/evidence/build-identity.json) · [Serialized version check](phase3/evidence/itch-serialized-version.json) · [Dated itch.io observation](phase3/evidence/itch-listing-observation.md)

## Audio comparison

All 406 itch.io and 442 Steam clips decoded successfully. Bank comparison used SHA‑256 over each complete FMOD bank. Decoded equality used canonical interleaved PCM16 samples, matching sample rate, channel count and frame count. The baseline compared all 179,452 build-to-build pairs with forward and reversed waveform screening. The labelled subset was also checked across linear playback speeds of 0.75×–1.25×. [Itch.io audio inventory](phase3/evidence/itch-all-audio.tsv) · [Steam audio inventory](phase3/evidence/steam-all-audio.tsv) · [Decoder method and limits](phase3/evidence/decoder-reference.md)

| Classification | Result |
|---|---|
| **Byte-identical bank** | 316 records per build have an exact bank counterpart. There are 310 shared bank hashes because some records are duplicates. |
| **Likely re-encoding** | 66 records per build had a same-name counterpart with a changed codec and close waveform and duration agreement. The threshold was absolute correlation ≥0.97, shorter-clip coverage ≥97% and a small duration difference. The category allows modest import or mixing differences. |
| **Cross-label audio** | July `[320210] Joseph` PathID 1133 matches the exact PCM of Steam `[320012] Joseph` PathID 1482. July `[320012] Joseph` PathID 1192 similarly matches Steam `[320210] Joseph` PathID 1419. Both names retain other same-name matches. The result supports cross-label reuse, with a one-to-one rename unproven. |
| **Other same-name changes** | Eight further records per build were waveform-similar and fell short of the re-encoding threshold. Three per build remain unresolved by the strongest exact or same-name test. |
| **No exact payload or name counterpart** | 49 Steam records and 13 itch.io records. The Steam group includes the 28 labelled effects. The earlier names in this group are wood footsteps. The turnover suggests changes to the set and does not trace any of the tagged sounds to an earlier recording. |

The method recovered 336 exact-PCM pair rows, including duplicate records. All had baseline full-overlap correlation at least 0.999998. The strongest raw result in the labelled speed sweep was about 0.792 and covered only 8.3% of the longer clip. No labelled speed candidate had absolute correlation ≥0.85 while covering ≥85% of both clips. Short common transients can produce elevated scores. The screen has limited sensitivity to large edits, time-stretch with pitch preservation, heavy mixing or shared subcomponents. [Exact and same-name pairs](phase3/evidence/audio-exact-and-same-name-pairs.tsv) · [Comparison summary](phase3/evidence/audio-comparison-summary.json) · [Positive controls](phase3/evidence/waveform-positive-controls.tsv) · [Transform controls](phase3/evidence/waveform-transform-controls.tsv)

## Code and development remnants

The July search found no substantiated explicit AI coding or audio provenance indicator. The two July Unity AI Assistant strings at metadata offsets `0xce343a` and `0xda09d9` resolve to the same Unity-owned `InternalsVisibleToAttribute` pattern as the Steam build. The `GGUF` candidate at `0x3351f` is identical in both framework resource files and has an invalid version field for that format. These findings support the earlier false-positive dispositions. [July byte-offset hits](phase3/evidence/itch-indicator-hits.tsv) · [Unity attributes for both builds](phase3/evidence/ai-assistant-attribute-comparison.tsv) · [Media signatures](phase3/evidence/itch-media-signatures.jsonl)

The project assembly scope contains 1,984 type records and 12,210 method records in July, compared with 2,224 types and 14,029 methods in Steam. The July pass searched 19,749 managed literal records. The four sanity-related Steam assemblies and the `TutorialSanityRecording` object had no observed July counterpart. Three settings or template TextAssets retain byte-identical hashes. Both builds have a CodeView link ending in `GameAssembly.pdb`; only the link is present in the inventoried builds. Metadata keys compare surviving names and arity, with no inference about authorship or unchanged method bodies. **The investigation found no substantiated evidence of AI-generated code.** [Assembly comparison](phase3/evidence/assembly-comparison.tsv) · [Method and type comparison counts](phase3/evidence/build-comparison-summary.json) · [Development remnants](phase3/evidence/development-remnants-comparison.tsv) · [Targeted search results](phase3/evidence/itch-il2cpp-review-summary.json)

The publisher's itch.io listing showed “No generative AI was used” when checked on 3 December 2026. That observation does not establish when the field was set. The earlier indexed Steam wording concerns artwork in a playtest and appears on a different storefront listing. A provider label in October cannot resolve whether a particular July sound or image was generated, and the comparison gives no basis to allege misconduct. [Publisher listing and date](phase3/evidence/itch-listing-observation.md) · [Public disclosure evidence](review/disclosure-sources.md)
