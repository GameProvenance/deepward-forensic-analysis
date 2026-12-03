# DEEPWARD initial forensic report

**Investigation date:** 3 December 2026. **Scope:** Windows demo App 5140530, depot 5140531.

## Findings

The depot contains 28 audio objects with ElevenLabs-labelled names or spelling variants. Each object has a complete, distinct shipped audio bank. Serialized object references connect the clips to game components for enemy sounds, footsteps, abilities and the HUD. These records support an ElevenLabs association. The investigator found no original source exports, prompts, processing logs or account records in the shipped build. Any conclusion about the creator or production workflow remains provisional. [Clip and bank evidence](evidence/tagged-audio.tsv) · [Component references](evidence/tagged-audio-references.tsv)

The scan found **no substantiated evidence of AI-generated code**, no attributable prompt remnants and no verified provenance metadata for generative artwork in this depot. This was a study of a compiled player. Stripping and import can remove source comments, authoring history and embedded source metadata. The initial absence of artwork metadata cannot resolve the publisher's separately documented historical disclosure. [Byte-offset hit review](evidence/indicator-hits.tsv) · [Embedded signature checks](evidence/media-signatures.jsonl) · [Storefront evidence](review/disclosure-sources.md)

## Build and file inventory

The inspected depot contained 82 regular files and 6,379,871,621 bytes. All files matched their baseline SHA‑256 values after inspection. The serialized header of `DEEPWARD_Demo_Data/globalgamemanagers` identifies Unity **6000.3.25f1** at offset `0x30`. The metadata header starts `af 1b b1 fa 27 00 00 00`, establishing IL2CPP metadata version 39. `GameAssembly.dll` is a Windows x64 PE with a zero CLR directory and IL2CPP exports. The build GUID is `c370f89e0efe464a8a422968bbb01d05`. [File inventory](evidence/inventory.tsv) · [Baseline SHA‑256](evidence/sha256-before.txt) · [First reread](evidence/sha256-verification.txt) · [Build identity](phase3/evidence/build-identity.json) · [Unity IL2CPP manual](https://docs.unity.com/en-us/engine/6000.3/manual/programming-environment/scripting-backends/il2cpp/il2cpp-introduction)

The metadata inventory yielded 122 assembly images, 17,093 types, 132,391 method definitions and 20,484 literal records. Metadata-to-native address mapping enabled selective read-only disassembly. Namespaces and serialized script references helped distinguish project code from Unity, framework and third-party packages. `Assembly-CSharp` itself contains vendor code and sample content. Full literal dumps and native method bodies are excluded from publication. [Assembly inventory](evidence/assemblies.tsv) · [Native call-site coordinates](phase2/evidence/native-direct-calls.tsv)

## Findings that did not establish AI use

| Observation | Evidence and interpretation |
|---|---|
| Unity AI Assistant | In `DEEPWARD_Demo_Data/il2cpp_data/Metadata/global-metadata.dat`, the strings at `0xcd0fbc` and `0xd6ca26` are arguments to `InternalsVisibleToAttribute` owned by `Unity.InputSystem.dll` and `UnityEngine.AudioModule.dll`. These are Unity assembly-level friend references. [Attribute decoding](evidence/ai-assistant-attributes.tsv) |
| Generated-code terms | `GeneratedCodeAttribute` at `0x1ff361` refers to `System.CodeDom.Compiler`. `generated with` at `UnityPlayer.dll` offset `0x1ddfc08` concerns a sprite's Full Rect setting. Cursor and navigation terms name ordinary APIs. [Offset table](evidence/indicator-hits.tsv) |
| Image, model and archive signatures | The `PNG` header candidate in `UnityPlayer.dll` at `0x1f91058` failed the first-chunk check. The exact `GGUF` match in a shipped framework resource had an implausible version. No tested C2PA manifest or XMP provenance marker validated. [Signature table](evidence/media-signatures.jsonl) |
| Development remnants | Both release builds have embedded links to absent `GameAssembly.pdb` files. The Steam build's `TutorialSanityRecording` TextAsset tracks an in-game HUD in 523 frames. Independent sampling correlated at 0.982 with the text table, and the table's source hash differs from the shipped video hash. An intermediate encode is plausible. These records identify build and measurement workflows, with no attribution to an AI tool. [Build identity](phase3/evidence/build-identity.json) · [Tutorial verification](evidence/tutorial-video.json) · [Remnant comparison](phase3/evidence/development-remnants-comparison.tsv) |

## Evidence examples

| Shipped Unity AudioClip | Asset record | Bank and example component |
|---|---|---|
| `Powerful_Zombie_Scream_4_ElevenLabs` | `DEEPWARD_Demo_Data/resources.assets` at `0x6cd7620`, PathID 1537 | `DEEPWARD_Demo_Data/resources.resource` at `0x2324300`. A `Game.Gameplay.AIConfig` pointer in `resources.assets` at `0x76fb9d4`. |
| `footstep_wood_very_loud_3_Elevenlabs` | `DEEPWARD_Demo_Data/resources.assets` at `0x6cd4ad0`, PathID 1432 | `DEEPWARD_Demo_Data/resources.resource` at `0x1278f20`. A `Game.Gameplay.ComponentFootSteps` pointer at `0x76f77d4`. |
| `deep_ui_notification_ElevenLabs` | `DEEPWARD_Demo_Data/sharedassets3.assets` at `0x4079b0`, PathID 31 | `DEEPWARD_Demo_Data/sharedassets3.resource` at `0x81cc0`. A `Game.GUI.HUDActivableItemControl` pointer at `0x5324e0`. |

Offsets are hexadecimal byte positions within the named files. The associated hashes and durations are available for all 28 objects. Initial component links establish serialized references. Phase 2 identifies routes from active scene objects and checks representative native calls. [Complete Phase 1 inventory](evidence/tagged-audio.tsv) · [Phase 2 gameplay analysis](Phase-2-Forensic-Report.md)
