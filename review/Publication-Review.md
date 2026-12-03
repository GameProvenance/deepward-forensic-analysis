# Publication review

Prepared 3 December 2026. The independent review passed. The final corrections and verification are recorded below. Committing and public release remain pending explicit approval.

## Independent approval

The reviewer verified all 96 publication checksums and all 86 public lineage hashes in the review version. They also verified 85 original artifact hashes using previously supplied evidence archives and checked the six native call-site records against the original disassembly excerpts. They reported no identifying information or material evidential misrepresentation.

The review covered the supplied evidence and the version identified by those checksums. It did not include a fresh extraction or a full audio-analysis rerun. The dependency pin, native reproduction instructions and this review update were made after the independent check. Final local verification covers the updated tree, including the added original script and its lineage entry.

## Repository contents

- The README and three revised reports document the Steam depot, gameplay reference analysis, and comparison with the July itch.io build. The evidence guide links substantive findings to specific tables and records. [README](../README.md) · [Evidence guide](EVIDENCE-GUIDE.md)
- Evidence includes audio metadata and hashes, serialized gameplay links, selected native call coordinates, file manifests, targeted IL2CPP findings and dated storefront observations. Exact vendor-labelled audio names and offsets are retained for verification. Dated page excerpts identify the specific listing observed. [Labelled clips](../phase2/evidence/labelled-audioclips.tsv) · [Gameplay routes](../phase2/evidence/clip-route-summary.tsv) · [Storefront sources](disclosure-sources.md)
- The bundle contains UTF-8 text. It excludes proprietary binaries, audio and artwork, complete decompiled material, raw diagnostic string dumps, private console logs and Git internals. The limited native evidence records call coordinates and method identifiers.

## Sanitisation and privacy

The staging process used an explicit file and field allowlist. It replaced operator, Steam cache, archive and build-machine paths with neutral labels. It removed local inventory modification times, dropped publisher identity fields and private diagnostic context, and replaced one identifying internal reference-lab label and one scene directory with consistent aliases. Where original file references and exact clip names matter to a finding, they remain alongside hashes and offsets. First-party source URLs remain attributable for independent checking.

The final privacy audit rechecked filenames and UTF-8 text for known personal and studio identifiers, private absolute paths, account and email identifiers, machine and network identifiers, credential patterns and private links. The audit found no remaining matches in those categories. The independent review ZIP normalises member timestamps and permissions and omits extra fields and comments. It preserves the version sent for independent review. Its contents can be audited independently of the repository owner or machine. Pattern matching can miss an identifier when its form is unknown.

## Evidence integrity and reproducibility

Original depot, archive, bank and comparison hashes are preserved in the evidence tables. The final source-artifact lineage records 87 original-to-public hashes. It identifies 60 byte-preserved artifacts and 27 redacted, projected or editorially revised items, including the three reports. A separate root checksum list covers the publication files. [Source-artifact lineage](source-artifact-lineage.tsv) · [Publication checksums](../SHA256SUMS.txt)

The offline verifier checks publication hashes, file coverage, Steam and itch.io inventory consistency, and the labelled-bank and comparison tables. Deeper reproduction uses independently obtained copies and scratch output. Final verification checked the publication files and their links to the original records. It also reproduced all six native call-site rows and confirmed the pinned codebook has the recorded SHA-256. A fresh extraction and full audio rerun fall outside the publication review. Condensed gameplay routes retain representative anchors and original occurrence counts. The code tables preserve contextual examples and the targeted search definitions. Portions of the original diagnostic output were excluded to limit redistribution. [Reproduction guide](REPRODUCIBILITY.md)

## Git isolation

The review workspace is a fresh local repository with the publication identity set in its own config and the specified origin recorded. Initialization and verification used an isolated environment with inherited Git overrides and the SSH agent variable removed. A selective, name-only review checked relevant inherited configuration. Credential values and stores were outside the inspection. Template hooks were omitted, the repository's hooks path is disabled, and local commit and tag signing are disabled. The branch has no commits, refs or staged files. The archive has no Git configuration or history.

## Outstanding questions

The evidence verifies the presence of the labelled Steam audio and static gameplay links. Original exports and project records would be needed to establish what ElevenLabs did, how the team obtained the sounds, or when they entered development. The investigation found no substantiated evidence of AI-generated code. The itch.io comparison did not establish that its disclosure was inaccurate. The dated Steam observations cannot establish the timing or reason for wording changes.

The inspection is limited to the two identified builds and the public storefront observations. [Phase 2 limitations](../Phase-2-Forensic-Report.md) · [Phase 3 limitations](../Phase-3-Forensic-Report.md)
