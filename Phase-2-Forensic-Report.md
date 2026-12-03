# DEEPWARD Phase 2 audio and storefront evidence

**Investigation date:** 3 December 2026. **Scope:** Steam demo App 5140530, depot 5140531, manifest 7052439152766848998.

## Labelled audio

The 28 tagged clips are all complete single-subsound FSB5 banks with independent SHA‑256 values and distinct decoded sample hashes. There are 27 stereo PCM16LE clips and one mono IMA ADPCM clip, all at 48 kHz. Durations range from 0.818020833 to 4.000000000 seconds. All FSB5 name tables are empty. The Unity names, including typos and case, are retained in the catalog. [Clip records, formats and hashes](phase2/evidence/labelled-audioclips.tsv) · [FSB5 headers](evidence/fsb-headers.tsv)

| Suffix as stored | Clips | Example |
|---|---:|---|
| `_eleven_labs` | 14 | `monster_angry_05_eleven_labs` |
| `_ElvenLabs` | 4 | `Short_zombie_dying_1_ElvenLabs` |
| `_Elevenlabs` | 5 | `CinmaticWoosh_reversed_customized_Elevenlabs` |
| `_ElevenLabs` | 5 | `deep_ui_notification_ElevenLabs` |

ElevenLabs documents a multi-variant workflow and 44.1 kHz MP3 or 48 kHz WAV downloads. Its API and official tools permit caller-controlled or tool-specific naming. The demo names show descriptive suffixes and editing labels, and they do not establish a first-party default filename. The repeated vendor labels are strong evidence of association. Direct generation, processing, third-party library sourcing and relabelling remain plausible. The shipping banks do not identify an original model or record of generation. [ElevenLabs sound effects guide](https://elevenlabs.io/docs/eleven-creative/playground/sound-effects) · [ElevenLabs API quickstart](https://elevenlabs.io/docs/eleven-api/guides/cookbooks/sound-effects) · [Official MCP filename helper](https://github.com/elevenlabs/elevenlabs-mcp/blob/main/elevenlabs_mcp/utils.py)

## Gameplay routes

One clip has a direct scene pointer chain, 20 have scene routes through agent settings, and seven have routes through an additional equipment setting. All 28 route from enabled components on active serialized scene hierarchies. Spawn choices, equipment selection and cooldown state affect actual gameplay playback. No runtime observation was attempted. [One trace for each clip](phase2/evidence/clip-route-summary.tsv) · [Script component data](phase2/evidence/component-reachability.jsonl) · [Settings joins](phase2/evidence/resource-settings-routes.json)

- **HUD.** In `DEEPWARD_Demo_Data/level3`, the `HUDGadgets` panel at the `0x5e1f4` pointer reaches `HUDActivableItemControl` PathID 214 in `sharedassets3.assets`. The clip pointer at `0x5324e0` reaches `deep_ui_notification_ElevenLabs`. The mapped `ReadyEffect` calls Unity `AudioSource.PlayOneShot` at `GameAssembly.dll` raw offset `0x629f23`. [Scene list](phase2/evidence/scene-build-list.tsv) · [Native call coordinates](phase2/evidence/native-direct-calls.tsv)
- **Hero and ability sounds.** The `GameplayDirector` anchors at `level4` offsets `0x2338e00` and `0x2338e10` join to the settings and Unity resource keys for hero footsteps, Stomp and Deadtime. The clip routes include each intermediate setting or prefab offset. [Representative scene IDs](phase2/evidence/scene-setting-occurrences.tsv) · [Clip route index](phase2/evidence/clip-route-summary.tsv)
- **Enemy sounds.** The active spawn zone at `level4` links to an agent ID at `0x2336398` that resolves to the prefab with the tagged screams and dying sounds. The basement spawn zone in `level7` includes two mutant IDs at `0x1bd510c` and `0x1bd5164`, with settings routes to the audio-bearing prefabs. [Settings joins](phase2/evidence/resource-settings-routes.json) · [Native spawn call coordinates](phase2/evidence/native-direct-calls.tsv)

Seven aligned byte matches in Mesh, NavMeshData and OcclusionCullingData were excluded from the typed component evidence. An aligned pointer pattern by itself can be accidental. [Original reference-candidate table](evidence/tagged-audio-references.tsv)

## Other audio and coding checks

Among the remaining 414 clips, 11 untagged wooden footsteps share a broad naming family. They produced no exact bank or PCM match to the tagged counterparts. Bank bytes were checked for selected provider strings and embedded metadata markers. The tests recovered no additional attributable audio provenance. The targeted review searched 2,224 type records, 14,029 method records, 12,731 project field records and 20,484 literals. **It found no substantiated evidence of AI-generated code.** Surviving definitions and literals cannot establish a private development workflow. [Audio name triage](phase2/evidence/audio-name-triage.tsv) · [Bank marker results](phase2/evidence/audio-payload-marker-hits.tsv) · [Code search scope](phase2/evidence/il2cpp-review-summary.json) · [Search expressions](phase2/evidence/il2cpp-search-expressions.txt)

## Steam disclosure and file count

Earlier indexed copies of the **parent** Steam app's page acknowledge a limited use of AI-assisted placeholder artwork. The retrieved versions did not discuss audio. Later review of the parent and demo pages did not find the disclosure heading. The observations establish a wording difference across the reviewed material. The exact edit timestamp, reason and private Steamworks submissions remain unknown. [Dated storefront observations](review/disclosure-sources.md)

Steam's local console recorded 97 entries for the download. The matching cached manifest identifies 82 regular files and 15 directories. Every regular file matched its manifest size and SHA‑1 and the local SHA‑256 baseline. [Manifest rows](phase2/evidence/manifest-entries.tsv) · [Redacted console excerpts and manifest identity](phase2/evidence/manifest-summary.json) · [Phase 2 SHA‑256 check](phase2/evidence/sha256-after-phase2.txt)
