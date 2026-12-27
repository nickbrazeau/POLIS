# Search evidence and validation plan

**Search cutoff 26 December 2026 UTC · Reading freeze 27 December** · [Third panel](../catalog/citation-benchmark.md) · [Sampling plan](citation-test.md) · [Replay](#replay-the-citation-comparison) · [Earlier comparison](../catalog/expanded-benchmark.md)

## Current routine search

The [48 definitions](../data/review/history/2026-12-26.29/search/queries.csv) retain all 46 original routes and make both broader vaccination searches permanent. The wider trial route drops the timing requirement. The second route allows evidence of a response without requiring trial language. Study assignment and observed repeated host measurements in the same people remain mandatory for eligibility.

The [first complete capture](../data/review/history/2026-12-26.29/search/run.json) and [repeat](../data/review/history/2026-12-26.29/search/replication.json) agreed on all returned identifiers and translations. The 18,653 query matches represent 14,114 distinct database keys, including 13,323 PubMed records. The [crosswalk](../catalog/search-screening.csv) locates every key in the original or additional ledger. Compared with the 46-query search, there were 10,405 additional database keys, 717 changes in query membership and no lost identifiers.

The [fixed plan](expanded-test.md) preceded source selection. The expanded routes found 100 of 112 fresh reports, up from 18 with the original strategy. Both the 90% discovery and 95% combined goals were missed. The [earlier 7 of 73](../catalog/reference-coverage.md) remains the published first result. The revised terms recovered 72 of those 73 known reports. The [fresh comparison](../catalog/expanded-benchmark.md) is the test of the revision.

## Systematic citation tracing

The [third test plan](citation-test.md) fixed the 48 searches, 3,925 auxiliary occurrences and [starting reports](../data/review/history/2026-12-26.30/tracing/seeds.csv) before any new bibliography was selected. A [third capture](../data/review/history/2026-12-26.30/tracing/baseline.json) reproduced the 48 queries. For every nonsuspended PubMed hit with an earlier positive main or additional decision, the search took one step in both directions through iCite and Europe PMC. No eligibility, date, language or ranking filter restricted those links. This added a citation route without editing the 48 queries or earlier decisions.

The [third panel](../catalog/citation-benchmark.md) compares 62/65 with 65/65 on the same reports. All three gains were published before 1990. Only two eligible reports included vaccination followed by controlled infection, and none assessed controlled infection alone. Earlier screening already contained 62 eligible reports, including 38 seeds. Outside all identifiable seed families, coverage was 23/26 and 26/26. None of these rates estimates the accuracy of screening. The [source and identity audit](citation-audit.md) explains the evidence limits and corrections.

## Controlled infection benchmark

The [controlled comparison](../catalog/controlled-benchmark.md) reuses the captured searches and links. Its [fixed plan](controlled-test.md) separates infection alone from prior vaccination and from historical controls. All 16 infection-only reports coded as original contributions and all three secondary analyses already had family links. The result on those 19 reports cannot validate retrieval in independent studies. Use the [audit guide](controlled-audit.md#offline-verification) to reproduce the comparison with `python3 scripts/controlled_coverage.py --check`. Later publication versions and follow-up readings do not alter the score.

## Original screening frame

The [vaccination amendment](vaccination.md) added four targeted searches, reran the earlier 42 and followed publication links from registries and GEO. The [original screening ledger](../catalog/review-progress.md) covers 3,969 source keys. The development checks below concern the 22 December infection question. They do not validate vaccine coverage.

## Historical search on 22 December 2026

The [primary search](../data/review/history/2026-12-22.2/run.json) yielded 3,208 database–identifier pairs. The [queue at that time](../data/review/history/2026-12-22.2/supplement/frame.csv) had 81 additional identifiers. Leads from a separate feasibility exercise are preserved outside the screening denominator. A search hit, a record in a queue and an independently eligible report are three different observations.

## Repeat on 26 December

All 46 primary strategies in the [new run](../data/review/run.json) reproduced the [23 December search](../data/review/history/2026-12-23.1/run.json) and its [same-day repeat](../data/review/history/2026-12-23.1/replication.json). The 3,709 identifiers, query memberships, recorded translations and both input tables were unchanged. The search version still identifies the 23 December frame on which the title readings were made. The most recent search date is 26 December UTC. An [earlier attempt that day](../data/review/history/2026-12-26.1/attempt.json) failed certificate verification and contributed no hits. This comparison covers several days. It cannot establish stability over a quarter.

A separate [repeat of 13 supplementary routes](../data/review/history/2026-12-26.1/supplement/run.json) used the current queue and its 3,125 PubMed aliases. Relative to 22 December, one identifier was added on each of three routes (Europe PMC body text, OpenAlex and citations of Carrat). Three identifiers entered and three left the two ranked resource and collection probes combined. Other returned sets were unchanged. The [occurrence ledger](../data/review/history/2026-12-26.1/supplement/occurrences.csv) separates a changed index from a changed queue match. The Europe PMC title and abstract route returned 309 items, of which 138 lacked an identifier match. These are [coverage checks](review-extension.md), outside the primary denominator. The Crossref ranked searches retain the original date limits.

The [citation ledger and summary](../catalog/historical-coverage.md) distinguish discovery from supplementary recovery in the two earlier reviews.

## What changed in the existing search

Six [grouping amendments](update.md#december-grouping-amendment) kept term vocabulary and query IDs stable. We compared the initial and amended searches on the same exposed [103 references](../data/review/history/2026-12-22.2/development-items.csv). Those references include off-scope material. The [plan review](plan-review.md) explains the baseline limitations.

| Publication period | Development IDs | Original discovery | Amended discovery | Amended with follow-up | Amended via any queue route |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before 1990 | 43 | 23 | 26 | 28 | 32 |
| 1990–2009 | 22 | 15 | 15 | 21 | 22 |
| 2010 onward | 38 | 30 | 30 | 30 | 32 |
| All | 103 | 68 | 71 | 79 | 86 |

Three earlier papers account for the change. The six extra matches in 1990–2009 include three retrieved only by pm7 and three retrieved by both pm7 and pm8. Two pre-1990 matches rely on pm8 alone. A score on these papers cannot estimate independent sensitivity. The pm6 discovery query itself contains author terms. Test an author-free variant on development material before freezing it. A direct identifier lookup, citation deliberately placed in the queue or search for a known report never supplies independent discovery evidence.

## Supplementary feasibility work

The [second capture](../data/review/history/2026-12-22.2/supplement/run.json) records exact parameters, retrieval limits, UTC times and digests. The [occurrence ledger](../data/review/history/2026-12-22.2/supplement/occurrences.csv) contains identifiers and positions, without abstracts. The [frame](../data/review/history/2026-12-22.2/supplement/frame.csv) holds the 3,289 keys at comparison. The [PubMed lookup](../data/review/history/2026-12-22.2/supplement/aliases.csv) recovered DOIs for 2,334 and PMCIDs for 1,509 of 2,631 queued PMIDs. Neither alias was present for 262. No observed alias mapped to multiple queued PMIDs. Match on the source identifier, PMID, PMCID, DOI or exact ISRCTN DOI alias. This misses some alternate versions. A shared identifier still needs a report check.

| Probe | Retrieved | Queue alias found | No match found |
| --- | ---: | ---: | ---: |
| Europe PMC title or abstract | 309 | 171 | 138 |
| Europe PMC body phrase with full-text availability filter | 1,599 | 221 | 1,378 |
| Europe PMC preprint subset of the title or abstract search | 23 | 5 | 18 |
| OpenAlex quoted phrase | 362 | 71 | 291 |
| Carrat, cited references | 111 | 75 | 35 |
| Carrat, citing articles | 864 | 49 | 815 |
| Adams-Phipps, cited references | 26 | 6 | 20 |
| Adams-Phipps, citing articles | 40 | 2 | 38 |
| EU Clinical Trials Register | 23 | 9 | 14 |
| Crossref dataset DOIs under 10.1186, all returned IDs matched the ISRCTN format | 93 | 4 | 89 |
| Crossref recent challenge papers, first 100 of 17,538 | 100 | 6 | 94 |
| Crossref longitudinal datasets, first 100 of 16,955 | 100 | 1 | 99 |
| Crossref respiratory transcriptomes, first 100 of 50,074 | 100 | 1 | 99 |

Of 3,750 occurrences, 621 had an identifier match, 3,128 did not and one reference lacked an indexed ID. The 3,128 occurrences reduce to 3,045 distinct namespace–identifier pairs before cross-source deduplication. These are candidates for route review. Never add those totals to the queue or call them newly discovered studies. The preprint search deliberately overlaps another search. A paper citing a review can be unrelated. Review the records against the agreed protocol before reporting incremental yield.

The unlinked entry was [Carrat](https://pubmed.ncbi.nlm.nih.gov/18230677/) reference 11. Its author, title, year and journal agree with [Cochran’s 1954 methods paper](https://doi.org/10.2307/3001666). Preserve the original missing link and the separate [manual check](../data/review/history/2026-12-22.2/supplement/checks.json). For [Adams-Phipps](https://pubmed.ncbi.nlm.nih.gov/36219704/) the reference endpoint covers the main article. The separate [historical workbook crosswalk](../data/historical.csv) captures a different unit.

The [initial attempt](../data/review/history/2026-12-22.2/supplement/initial/run.json) used aliases from the cited bibliography alone. OpenAlex returned HTTP 401 on the second cursor page. The repeated search used [documented basic paging](https://help.openalex.org/api/paging/) within its limit. The full PMID crosswalk changed several overlap counts. Among the 12 comparable searches the two ranked probes cr-resource and cr-collection each lost one DOI and gained one. The other ten sets were stable. The [initial identifiers](../data/review/history/2026-12-22.2/supplement/initial/occurrences.csv) preserve these differences. Each capture represents one observation of a mutable index.

The three [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-for-using-the-crossref-rest-api/) ranked probes located the [P0055 publication](https://doi.org/10.1038/s41541-026-01601-x) at rank 4, [HR-VILAGE descriptor](https://doi.org/10.1038/s41597-026-08752-5) at rank 1 and [Lan collection](https://doi.org/10.12688/f1000research.162267.1) at rank 4. Direct DOI checks found all three in Crossref, one in Europe PMC and none in PubMed. Indexing may change. These were known targets used to choose terms and time windows. All three are separate supplementary leads. The ranked probes are incomplete and too broad for routine promotion.

## Reproduce the checks

```sh
python3 scripts/audit_search.py
python3 scripts/supplement.py --verify data/review/history/2026-12-26.1/supplement
python3 scripts/supplement.py --verify data/review/history/2026-12-22.2/supplement
```

For a live comparison use new output paths. The live supplement repeats the dated probe parameters including the original date bounds. Prespecify any new date windows before the next capture. Inspect incomplete attempts and changes independently of the frozen build.

```sh
python3 scripts/audit_identifiers.py .work/new-aliases.csv --compare data/review/history/2026-12-23.1/pubmed-aliases.csv
python3 scripts/supplement.py .work/new-probes --aliases .work/new-aliases.csv
python3 scripts/supplement.py --verify .work/new-probes
```

## How to measure independent performance

The benchmark counts both general and vaccine-specific PubMed discovery queries. In the 23 December frame, 314 of 2,918 direct PubMed hits appeared only in `vp1` or `vp2`, including three in both. The earlier scorer omitted both queries. This affected the prospective scoring code only. All hits were already in the screening queue. The subsequent retrospective comparison included both vaccine queries. The [vaccine links](../data/review/vaccine_links.csv) were traced on 23 December. The 26 December rerun covered the primary strategies and supplementary probes.

1. Obtain approved scope and a team separate from query tuning. Independently identify possible reports through multiple review bibliographies, registry evidence, public collections and expert nomination. Do not distribute the search results, this exercise or example lists to the assemblers. Record the sampling design and exclusions. Preserve independence of all related reports in a study family.
2. Use `python3 scripts/benchmark.py prepare .work/validation`. Complete `plan.json` with the approved protocol version, sampling frame, PubMed index cutoff, documented independence check, strategy reference and any prespecified supplemental route descriptions. The cutoff is the UTC search date. Keep the prepared strategy digest with the plan. The query identifiers, databases, roles and exact terms must match the proposed search at freezing and scoring. Allowed route keys are `second_index`, `registry_link`, `backward`, `forward`, `data_link`, `preprint` and `other_prespecified`. Exclude control lookups. Keep the panel, family crosswalk and source evidence in approved local storage.
3. In `panel.csv` record one report per row. Give its family, year, stable PMID or lowercase DOI, source frame, eligibility evidence, locator and PubMed coverage at cutoff (`yes`, `no` or `unknown`) with evidence. Record independent codes and votes (`eligible`, `exclude` or `unclear`), a distinct adjudicator for discordance, reason and date. Keep original locked assessments. The new template prepopulates `development.csv` with all three external publication pools, unresolved and disputed identifiers, and earlier known exposures. Preserve the identifiers, verified DOI redirects and rows for named registrations. Reconcile the `prior-` family labels with new study links. You may merge groups while keeping all previously linked items together. Add any other development families, aliases and sources of exposure. Original family labels also remain blocked after a merge. Only the three previously locked benchmark inputs can replay without the full current exposure register. The tool additionally checks the 103 [development IDs and their DOI aliases](../data/review/history/2026-12-22.2/development-aliases.csv), historical references, documented vaccine examples, available aliases and three known target DOIs. See the [AI search review](search-peer-check.md). Only the team can detect unrecorded exposure or a hidden family link.
4. Run `python3 scripts/benchmark.py freeze .work/validation` before disclosing retrieval or revising terms. Preserve the digest independently with a timestamp, versioned strategy and approved protocol. A hash detects changes, without proving when an item was written or who saw it. Aim for at least 100 eligible unexposed reports with 25 or more from each era. If short, report the gap before interpreting results. Never refill an era after looking at misses.
5. Obtain a separate capture of actual search routes, with source URL, locator and date. In `events.csv` enter retrieved PMIDs or DOIs under `record`. For an entire declared route with zero results or an outage enter one `zero` or `unavailable` row with a reason and no identifiers. Preserve every hit in the original source output. Supply the unselected route events, never a list made by looking up the panel. The program reads the PubMed searches directly from the evaluated checkout.
6. Use `python3 scripts/benchmark.py score .work/validation --digest "$FROZEN_DIGEST"` with the previously recorded digest. Inspect `comparison.json`, the full report-level decisions and every miss. Report discovery and discovery plus targeted follow-up among indexable reports. Combined coverage uses all eligible held-out reports. An unavailable route makes the assessment incomplete. Count families represented by any report separately. Human reviewers must verify cutoff, dates, actual query provenance and aliases.
7. Interpret the 90% discovery, 95% combined and 90% per-era combined targets as proposed operating goals. Include uncertainty and sample composition. The program provides two-sided exact binomial reference intervals. A purposive set or correlated reports do not satisfy that sampling model. Report family-level results and repeat with a new holdout after any tuning.

See the [first selection](reference-sources.md), [original result](../catalog/reference-coverage.md), [second external comparison](../catalog/expanded-benchmark.md) and [third comparison](../catalog/citation-benchmark.md). A new prospective panel and specialist review remain outstanding. The [search reporting record](search-reporting.md) describes the other limitations.

## Replay the citation comparison

The [third reference set](citation-audit.md) has its own assignment and a separate decision freeze. Start in a clean checkout. The following commands need no network. The export commands each create a new directory. Choose unused names when repeating them.

```sh
python3 scripts/citation_review.py
python3 scripts/citation_capture.py
python3 scripts/citation_graph.py --export .work/replay-citations
python3 scripts/citation_coverage.py --export .work/replay-panel-3
python3 scripts/benchmark.py freeze .work/replay-panel-3
python3 scripts/benchmark.py score .work/replay-panel-3 --digest 49df4ad0c14f802488f40db04fcde00a323c7162a6c55f9d44c4d5f5cc53a2d3
cmp .work/replay-panel-3/comparison.json .work/replay-panel-3/traced.json
python3 scripts/build.py --check
```

The graph command does not read the third panel. It verifies the 48-query repeat, reconstructs the starting register from earlier decisions and checks both sets of links. The coverage command scores the baseline, full trace and two-seed rule. The separate scorer uses the [locked reference digest](../data/review/history/2026-12-26.30/validation/freeze.json). The build compares all three results to their archives, verifies the [one-event correction](citation-audit.md#discrepancies-found-in-review) and regenerates the report and queue in memory. The [public evidence pointers](../data/review/history/2026-12-26.30/validation/lines.csv) allow checks of structure and hashes. With the original private bibliographic responses, `python3 scripts/check_reference_material.py --traced .work/third-citation-cache` also reconstructs the masked files without writing the passages to the catalog.

## Refresh the citation lists

These optional commands contact public indexes. Use a new directory each time. They compare later links on the same starting set against the published capture. They cannot change a benchmark score. A new seed rule or a new starting set needs a separately versioned plan.

```sh
R=.work/trace-refresh
mkdir -p "$R"
python3 scripts/citation_fetch.py "$R/first"
python3 scripts/citation_fetch.py "$R/repeat"
python3 scripts/citation_capture.py --export "$R/first" "$R/repeat" "$R/projection"
python3 scripts/citation_aliases.py "$R/first" "$R/identities"
python3 scripts/citation_aliases.py "$R/first" "$R/identities" --export "$R/projection/aliases.json" --pubmed "$R/pubmed"
cp "$R/pubmed/pubmed-identities.json" "$R/projection/"
python3 scripts/citation_graph.py --projection "$R/projection" --export "$R/inspection"
```

Run each command only after the preceding command succeeds. A failed request is not a zero. Resume an incomplete collector by adding `--resume` to that collection command. Cached responses have URL and byte digests. A completed link capture cannot be resumed. Run the repeat after the first capture finishes. The identity export can reuse its PubMed response cache after interruption. Keep raw responses private.

Inspect `inspection/refresh.json` for within-pair differences and changes since publication. Compare `inspection/workload.json`, the endpoint coverage and the resulting CSVs with their published counterparts. The identity lookups only supply aliases for returned links. A fresh collection can be incomplete or contain new conflicts. Investigate coverage, differing identifiers and later corrections before using a queue. No refresh enters the original score, main ledger or additional review.

## Replay the expanded comparison

The first three commands verify the archived assignment, eligibility, results and after-the-fact checks offline. The export writes a second copy of the full reference inputs and all 3,925 eligible-route occurrences to a new ignored directory. Use the digest recorded [before scoring](../data/review/history/2026-12-26.29/validation/freeze.json). The ordinary scorer should reproduce `fresh-expanded.json`. The archive verifier handles machine-level differences in floating-point intervals.

```sh
python3 scripts/expanded_review.py
python3 scripts/expanded_coverage.py
python3 scripts/search_diagnostics.py
python3 scripts/expanded_coverage.py --export .work/expanded-replay
python3 scripts/benchmark.py freeze .work/expanded-replay
python3 scripts/benchmark.py score .work/expanded-replay --digest c3cfc05ee4e0346ae81544f4207e945df7e5ecc7e84fee88ca3b21d899f56f76
```

The two strategies use identical auxiliary evidence. The fixed [occurrences](../data/review/history/2026-12-26.1/supplement/occurrences.csv) contributed 3,619 occurrences with identifiers and the retained [links](../data/review/vaccine_links.csv) supplied 306. Lookup and bibliography imports earn no credit. The archive pairs the [original strategy and fresh reports](../data/review/history/2026-12-26.29/evaluation/fresh-original.json) with the expanded strategy on [fresh](../data/review/history/2026-12-26.29/evaluation/fresh-expanded.json) and [known](../data/review/history/2026-12-26.29/evaluation/known-expanded.json) reports.

**Optional evidence replay.** With the original private responses and URL-derived receipts, run `python3 scripts/check_reference_material.py --expanded .work/second-citation-cache`. This checks citation and alias evidence and reconstructs the masked files in memory. It compares each SHA-256 digest and line locator. The public archive provides the identifiers, digests and positions. Reproducing the underlying text requires the original cache. The public score replay runs without it.

**Diagnostic checks after scoring.** To repeat the public metadata checks on both panels' 180 indexed vaccination reports, use `python3 scripts/search_diagnostics.py --collect .work/clauses-new`. This restricts ESearch to fixed groups of up to 40 known PMIDs and saves the translations. Only this restricted check accepts the exact empty-result notice on a verified zero. The [clause receipt](../data/review/history/2026-12-26.29/diagnostics/clauses.json) and [report-level matches](../catalog/benchmark-clauses.csv) explain where the vocabulary requirements exclude known reports. For the separate [workload estimate](../data/review/history/2026-12-26.29/diagnostics/workload.json), `python3 scripts/search_diagnostics.py --workload-terms` prints the four expressions. Each was sent twice to PubMed ESearch by POST with `db=pubmed`, `retmode=json` and `retmax=0`, reversing order on the second pass. The two totals, their intersection and the difference agree. No publications from this count enter any score or screening list.

## Replay the frozen comparison

The original comparison uses the 26 December search, the retained publication links and the [panel frozen in edition 2026-12-26.18](../data/review/history/2026-12-26.18/reference/freeze.json). All seven hits in the 73 eligible external reports were in PubMed. The [later recovery analysis](../catalog/reference-recovery.md) is separate. No person reviewed the panel or verified completeness.

Run the first three commands for offline checks. The remaining commands create a fresh, ignored directory and exercise the original benchmark interface. Choose an unused path on each run.

```sh
python3 scripts/reference_review.py
python3 scripts/reference_coverage.py
python3 scripts/supplementary_search.py data/review/history/2026-12-26.19/supplemental/repeat --verify --compare data/review/history/2026-12-26.19/supplemental/first
python3 scripts/reference_coverage.py --export .work/comparison-replay
python3 scripts/benchmark.py freeze .work/comparison-replay
python3 scripts/benchmark.py score .work/comparison-replay --digest bee93e22133d4237abb507022a93e60f8fef3d337b27cd9f85c45a4360d9f8a1
```

The benchmark records the running edition in its output. The replay checker uses the original edition label, reproduces the discrete fields and permits machine-level differences in interval calculations. Inspect [the saved result](../data/review/history/2026-12-26.19/reference-result/comparison.json) for the original machine-readable output.

To collect the follow-up again, run `python3 scripts/supplementary_search.py .work/new-follow-up --compare data/review/history/2026-12-26.19/supplemental/first` from the same checkout. The command requires a new directory. It stops on warnings, truncated results or a count above the supported retrieval limit. Preserve any change in translations, added or lost identifiers and the capture time. If a query needs splitting, define and record a new version before collecting. Do not replace the two archived runs or treat a later result as validation of the strategy.
