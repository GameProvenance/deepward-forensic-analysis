# DEEPWARD forensic analysis

GameProvenance examined two Windows builds of DEEPWARD using static analysis. The evidence covers the itch.io **0.1.3-beta** archive listed on 24 July 2026 and the Steam demo App **5140530**, depot **5140531**, manifest **7052439152766848998**. The findings apply to these identified builds.

## Executive summary

| Evidence level | Finding |
|---|---|
| **Confirmed** | The Steam demo contains 28 distinct audio banks whose Unity object names reference ElevenLabs or spelling variants. Each has a static route from a packaged gameplay scene to an audio component. The game was never run, so playback in a particular session was not observed. [Audio inventory](phase2/evidence/labelled-audioclips.tsv) · [Gameplay routes](phase2/evidence/clip-route-summary.tsv) |
| **Strong indication** | The repeated vendor labels across several sound families are strong evidence of ElevenLabs association. The published assets do not establish the original downloads, whether each effect was generated or processed with the service, or who supplied it. [Naming and format analysis](Phase-2-Forensic-Report.md) |
| **Confirmed historical statement** | An indexed copy of the parent game's Steam listing disclosed AI-assisted placeholder artwork. The reviewed wording did not discuss audio. The parent and demo listings checked later showed no disclosure section. [Dated storefront observations](review/disclosure-sources.md) |
| **Bounded negative finding** | None of the 28 labelled effects had an exact or convincing waveform counterpart in the July itch.io beta. The comparison did not establish that itch.io's disclosure was inaccurate. Neither build yielded substantiated evidence of AI-generated code. [Build comparison](Phase-3-Forensic-Report.md) · [Code findings](review/EVIDENCE-GUIDE.md#code-and-tool-markers) |

Both builds use IL2CPP. Steam's 97 manifest entries consist of 82 regular files and 15 directories. All 82 regular files matched Steam's SHA‑1 manifest and the local SHA‑256 baseline. The original itch.io ZIP and all 70 extracted files also passed SHA‑256 verification. [Steam manifest](phase2/evidence/manifest-entries.tsv) · [Itch.io integrity](phase3/evidence/itch-extracted-sha256-check.tsv)

## Reports and review material

1. [Initial investigation](Initial-Forensic-Report.md) covers the depot, Unity build, preliminary audio evidence and rejected false positives.
2. [Phase 2](Phase-2-Forensic-Report.md) documents the audio inventory, gameplay routes, storefront history and Steam file-count reconciliation.
3. [Phase 3](Phase-3-Forensic-Report.md) compares all 406 itch.io clips with all 442 Steam clips and separates exact matches from likely re-encodes and uncertain relationships.

The [evidence guide](review/EVIDENCE-GUIDE.md) maps the claims to individual files. [Reproduction instructions](review/REPRODUCIBILITY.md) cover both offline table checks and analysis with lawfully obtained copies of the builds. The [publication review](review/Publication-Review.md) records the independent approval, privacy audit and scope of final verification.

This repository contains reports, text evidence and analysis scripts. Game binaries, media payloads, complete source or decompiled assemblies and private workspace details are excluded. Original hashes and hashes for this public copy serve different purposes. [Source-artifact lineage](review/source-artifact-lineage.tsv) · [Publication checksums](SHA256SUMS.txt)
