# DEEPWARD forensic analysis

GameProvenance examined the July 2026 itch.io beta and two Windows builds of the Steam demo using static analysis.

## December 2026 update

All **28 original ElevenLabs labels** disappeared from the December Steam demo. **Seven effects retain identical audio under new names**, **four retain closely matching modified audio**, and **17 were replaced** in their documented gameplay roles. The comparison covers Steam demo app **5140530**, depot **5140531**, October manifest `7052439152766848998` and December manifest `6350116813395597530`. [Phase 5 addendum](Phase-5-Forensic-Report.md) · [Per-effect evidence](phase5/evidence/priority-28-audio-comparison.tsv)

Recently indexed copies of the official Steam **parent game** listing, app **4709270**, disclosed generated placeholder sound effects. The English disclosure reads as follows.

> Some generated sound effects were used as placeholders during development.

[Indexed Brazilian Portuguese listing, observed 8 December 2026](https://store.steampowered.com/app/4709270/DEEPWARD/?l=brazilian)

> These will be replaced soon and will not be included in the full version of the game.

[Indexed Spanish listing, observed 8 December 2026](https://store.steampowered.com/app/4709270/DEEPWARD/?l=spanish)

On 8 December, the signed-out live English and Brazilian Portuguese parent pages showed no disclosure section. The demo URLs redirected to the parent. The indexed wording names no specific manifest or effects. [Dated store observations](phase5/Steam-Disclosure.md)

## July and October findings

| Evidence level | Finding |
|---|---|
| **Confirmed** | The October Steam demo contains 28 distinct audio banks whose Unity object names reference ElevenLabs or spelling variants. Each has a static route from a packaged gameplay scene to an audio component. The game was never run, so playback in a particular session was not observed. [Audio inventory](phase2/evidence/labelled-audioclips.tsv) · [Gameplay routes](phase2/evidence/clip-route-summary.tsv) |
| **Strong indication** | The repeated vendor labels across several sound families are strong evidence of ElevenLabs association. The published assets do not establish the original downloads, whether each effect was generated or processed with the service, or who supplied it. [Naming and format analysis](Phase-2-Forensic-Report.md) |
| **Confirmed historical statement** | An indexed copy of the parent game's Steam listing disclosed AI-assisted placeholder artwork. The reviewed wording did not discuss audio. The parent and demo listings checked later showed no disclosure section. [Dated storefront observations](review/disclosure-sources.md) |
| **Bounded negative finding** | None of the 28 labelled effects had an exact or convincing waveform counterpart in the July itch.io beta. The comparison did not establish that itch.io's disclosure was inaccurate. Neither build yielded substantiated evidence of AI-generated code. [Build comparison](Phase-3-Forensic-Report.md) · [Code findings](review/EVIDENCE-GUIDE.md#code-and-tool-markers) |

The July and October builds use IL2CPP. Steam's 97 manifest entries consist of 82 regular files and 15 directories. All 82 regular files matched Steam's SHA‑1 manifest and the local SHA‑256 baseline. The original itch.io ZIP and all 70 extracted files also passed SHA‑256 verification. [Steam manifest](phase2/evidence/manifest-entries.tsv) · [Itch.io integrity](phase3/evidence/itch-extracted-sha256-check.tsv)

## Reports and review material

1. [Initial investigation](Initial-Forensic-Report.md) covers the depot, Unity build, preliminary audio evidence and rejected false positives.
2. [Phase 2](Phase-2-Forensic-Report.md) documents the audio inventory, gameplay routes, storefront history and Steam file-count reconciliation.
3. [Phase 3](Phase-3-Forensic-Report.md) compares all 406 itch.io clips with all 442 Steam clips and separates exact matches from likely re-encodes and uncertain relationships.
4. [Phase 5](Phase-5-Forensic-Report.md) compares the October and December Steam demos. [Reproduce Phase 5](phase5/REPRODUCIBILITY.md) · [Phase 5 publication audit](phase5/Publication-Review.md)

The [evidence guide](review/EVIDENCE-GUIDE.md) maps the claims to individual files. [Reproduction instructions](review/REPRODUCIBILITY.md) cover both offline table checks and analysis with lawfully obtained copies of the builds. The [publication review](review/Publication-Review.md) records the independent approval, privacy audit and scope of final verification.

This repository contains reports, text evidence and analysis scripts. Game binaries, media payloads, complete source or decompiled assemblies and private workspace details are excluded. Original hashes and hashes for this public copy serve different purposes. [Source-artifact lineage](review/source-artifact-lineage.tsv) · [Publication checksums](SHA256SUMS.txt)
