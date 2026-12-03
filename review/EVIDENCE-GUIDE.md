# Evidence guide

## Claim review

| Question | Tables to use | How to challenge the claim |
|---|---|---|
| Are the tagged banks distinct and shipped? | [Unity names and bank hashes](../phase2/evidence/labelled-audioclips.tsv) · [FSB5 metadata](../evidence/fsb-headers.tsv) | Check each object and resource offset, then compare bank hashes and sample hashes. Case and spelling variants are preserved. A vendor suffix establishes a naming association and cannot independently identify a generator. |
| Can game code reach the audio? | [28 clip routes](../phase2/evidence/clip-route-summary.tsv) · [Component owners](../phase2/evidence/component-reachability.jsonl) · [Settings joins](../phase2/evidence/resource-settings-routes.json) · [Call-site addresses](../phase2/evidence/native-direct-calls.tsv) | For the HUD, join the direct pointer to PathID 214 and then to its clip. For the other routes, resolve scene agent IDs and settings paths through the recorded ResourceManager pointer. The settings JSON retains representative anchors and occurrence counts. Static links do not establish playback timing or frequency. |
| Could a Steam effect be a renamed July sound? | [Exact and same-name pairs](../phase3/evidence/audio-exact-and-same-name-pairs.tsv) · [Name-independent waveform candidates](../phase3/evidence/labelled-best-waveform-candidates.tsv) · [Speed and reversal candidates](../phase3/evidence/labelled-speed-screen.tsv) · [Controls](../phase3/evidence/waveform-positive-controls.tsv) | Join by build and artifact `key`, then compare bank SHA‑256, encoded frames and decoded samples before using names. Cross-label dialogue matches demonstrate that names alone are insufficient. Inspect both correlation and overlap. |
| Does 97 conflict with 82? | [97 manifest entries](../phase2/evidence/manifest-entries.tsv) · [Redacted console lines](../phase2/evidence/manifest-summary.json) | Count the 15 directory-flag records separately. File sizes, SHA‑1 and baseline SHA‑256 cover all 82 regular files. |
| What did the public pages say? | [Dated source observations](disclosure-sources.md) | Keep the parent Steam app, the demo and the itch.io beta distinct. Treat the indexed text as a dated research observation. A fresh request to the URL may show newer wording. |

Join an audio row by exact clip name when using the Phase 2 route table. In the comparative indexes, `key` is a serialized file name plus PathID, and a PathID is local to its original file and build. File offsets are hexadecimal. A preferred virtual address is relative to the preferred image base recorded by the PE. Raw offsets identify byte locations in the original files.

## Code and tool markers

[Steam offset candidates](../evidence/indicator-hits.tsv) and [itch.io offset candidates](../phase3/evidence/itch-indicator-hits.tsv) retain matched terms, original file names, offsets and dispositions. Adjacent printable strings and raw asset data were omitted. [The cross-build attribute record](../phase3/evidence/ai-assistant-attribute-comparison.tsv) resolves both Unity AI Assistant strings to Unity-owned friend attributes. [Steam search scope](../phase2/evidence/il2cpp-review-summary.json), [July search scope](../phase3/evidence/itch-il2cpp-review-summary.json) and their adjacent search-expression files identify the denominators and targeted checks. The marker tables contain representative contextual entries and any explicit hits. Entire metadata collections, generic URL dumps and full disassembly are excluded.

## Integrity

The original depot and archive checksum values refer to the examined game bytes. The [source-artifact lineage table](source-artifact-lineage.tsv) records original analytical artifact hashes and the hashes of their public copies or projections, including the privately held original reports. The root [publication checksums](../SHA256SUMS.txt) verify the text files in this distribution. Sanitised filenames or aliases can differ from the original display. Original bank hashes, file hashes and coordinates remain the reference for independent verification.
