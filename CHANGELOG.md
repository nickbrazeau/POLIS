# Release history

## Dashboard publication · 28 December 2026

- Add the [project summary](catalog/dashboards/summary.html), [study quality](catalog/dashboards/study-quality.html), [RNA quality](catalog/dashboards/rna-quality.html) and [decision register](catalog/dashboards/rna-decisions.html) as offline HTML files. The dashboards contain aggregate data only.
- Include the exports in the public checksums and document how to verify the [reviewed source commit](docs/verification.md#dashboard-files). The evidence map, judgments and analysis selection are unchanged.

## 2026-12-28.4 · Independent RNA adjudication

- Preserve both first-pass source and screening ballots. Record adjudication of all three initial citation differences and all 11 [assignment and enrollment questions](docs/rna-adjudication.md). Ten citation classifications changed.
- Separate incompatible clinical populations, technical coverage and visit definitions. Retain the Imperial baseline code without assigning an elapsed interval, add the CVIA planned reference visit and distinguish VAX-010 day-21 availability from subsequent follow-up. Expression values and inclusion remain unchanged.
- Expand [on-demand monitoring](docs/update.md#refresh-rna-provenance) to 68 sources. Detect version, structured authorship, availability and notice edits. Keep historical captures replayable, enforce the Imperial trial bounds on proposed keys and reject ambiguous filter types.

## 2026-12-28.3 · RNA provenance supplement

- Document the [Duke, Imperial and vaccine decisions](docs/rna-provenance.md) without changing the main discovery edition, outcome appraisals or RNA selection. Explain the extra CVIA 057 randomization and confirm the DEE4 alias. Retain the open questions as separate claims.
- Distinguish the [30 populations](data/review/history/2026-12-28.3/rna-provenance/denominators.csv) used in the trial and RNA reports. Preserve the conflicting VAX-010 allocations and the distinction between RNA selection and clinical follow-up.
- Add [on-demand source checks](docs/update.md#refresh-rna-provenance), offline replay and an optional local companion to the analysis copy. Verify private technical keys and assess new evidence without assigning individuals or transferring data.

## 2026-12-28.2 · Review the expression matrices independently

- Add the [transcriptomic dashboard](catalog/rna-quality.html), [19 source summaries](catalog/rna-series.csv) and [28 cohort and specimen reviews](catalog/rna-quality.csv). Report matrix quality separately from the availability of repeated visits.
- Freeze [eight technical priorities](catalog/rna-quality.md) under the [RNA criteria](docs/rna-quality.md). Keep clinical outcomes outside selection. Preserve the earlier 31 result decisions.
- Check the [processing descriptions](docs/rna-quality.md#source-reported-processing) and evaluate the one explicit sample batch field separately from the decision rule.
- Verify the original source tables, masks, sample order, 5,541 profiles and 140 baseline-normalized references. Preserve all inputs. Keep the derived sample indexes private.

## 2026-12-28.1 · Lock the study shortlist against the available records

- Add an [offline dashboard](catalog/quality-lock.html) with report-level reasons and distinct views of linked pairs, participants and repeats.
- Freeze [31 outcome decisions](catalog/quality-lock.csv), including [three verification priorities](catalog/quality-lock.md). No selected result reached low risk. The original reporting shortlist stays separate.
- Correct Davenport’s validation coverage to 101 of 102 slots. All 17 people have repeated observations. Sixteen have all six. Preserve the historical grades and ballots and flag the missing-data judgment for reassessment.
- Verify [the validation window and the full Duke cohort](docs/quality-lock.md) separately. Preserve all original RNA, clinical and study files. No authorization, pooling or clinical interpretation follows from this data check.

## 2026-12-27.7 · Trace Duke DEE2 titers and specimen times

- [Verify the reported scale](docs/linkage.md#duke-titer-units-and-collection-times) for 12 of 33 numeric follow-up pairs using a companion clinical table. Flag the remaining 21 as inferred. Retain every original value, bound and nondetection.
- Confirm matching reported hours for nine pairs across six people. Leave two longer codes and one discordant day unresolved. Keep all schedule labels and the zero count of verified simultaneous pairs.
- Add an [aggregate audit](data/review/history/2026-12-27.7/duke/audit.json) and optional private replay. Count DEE2 once. No change to the search, RNA collection, other cohorts or outcome appraisals.

## 2026-12-27.6 · Clarify the Walters qPCR scale and audit the zero codes

- Record [GAPDH-normalized 40 − ΔCt](docs/linkage.md#walters-qpcr-scale-and-zeros) as the published scale. Correct the supplementary figure reference to S6. Both entries above 40 recur in the separate Figure 3 workbook.
- Keep 168 numeric zeros unresolved. Distinguish the 296 workbook entries from the paper’s 148 qRT-PCR samples. Document the figure checks and [source receipts](data/review/history/2026-12-27.6/measurement/sources.csv).
- Add an [offline measurement check](scripts/walters_measurement.py). Preserve the original readings, matched visits, expression collection, risk judgments and earlier archived editions.

## 2026-12-27.5 · Resolve Walters study days and reconcile FLU010 assay records

- Verify [296 clinical visits in Walters](docs/linkage.md#walters-2025) across 74 participants. Link 550 RNA samples by study day and retain 541 under the original strict filter. [Count each visit once](catalog/walters-days.csv) across tissues. Preserve ambiguous zeros and leave day 5 unassigned.
- Reconcile the [FLU010 records](docs/linkage.md#flu010) across GEO, BioSample, SRA and ENA. Keep the 755 bulk columns, 44 single-cell RNA samples and 39 accessibility records separate. Exclude older comment labels and document the missing clinical and final sample keys.
- Update the [linkage explorer](catalog/linkage.html) and [controlled inventory](catalog/viral-load.md). Leave the original expression file, Duke and vaccine data, eligibility, bias judgments and benchmarks unchanged. Public evidence remains aggregate only.

## 2026-12-27.4 · Link reported viral measurements to host RNA

- Add an [offline search](catalog/linkage.html) with dispositions for [1,215 record IDs](catalog/linkage-records.csv) and [215 resources](catalog/linkage-series.csv). Distinguish direct checks from metadata screens and record the missing evidence.
- Verify the 17 Duke DEE2 participants against four overlapping expression releases. Of 355 RNA rows, 118 have nominal follow-up pairs and 34 have reference-day pairs. Keep upper limits separate and leave the exact visit field negative. Document the [source and timing checks](docs/linkage.md).
- Keep 82 single-time vaccine RNA samples and their later shedding outcomes outside the longitudinal collection. Retain prior eligibility, publication and bias decisions. Distribute only aggregate findings and verification tools. The expression file is unchanged.

## 2026-12-27.3 · Assess bias for specific results and separate the contributing groups

- Record [independent AI appraisals](catalog/risk-of-bias.md) for all 25 distinct papers across the original 19 infection reports, four sequential reports and three-report shortlist. Keep six additional checks separate. None met the low-risk standard.
- Show 186 [domain judgments](catalog/bias-domains.csv), 330 [checklist answers](catalog/bias-items.csv), original readings, adjudications and 18 reassessments of 17 reports. Two targeted checks clarify enrollment and assay-specific follow-up. Report the limits of the [local adaptation](docs/bias-protocol.md).
- Separate study assignment from the group that supplied the [analyzed measurement](catalog/result-groups.csv). In FLU010, Thistlethwaite’s primary single-cell comparison concerns placebo recipients. The [supplement](https://ars.els-cdn.com/content/image/1-s2.0-S2211124725010836-mmc1.pdf#page=10) distinguishes both arms. A further review found incompatible counts for a common analysis population and leaves the exact number of pairs unresolved. In the earlier 19-report panel, the Walters 2025 serum result is mixed. Preserve the earlier ledgers and benchmark.
- Add the [offline guide](catalog/risk-of-bias.html), a result-level catalog tab with CSV export and a [viral-load audit](catalog/viral-load.md). Some papers measured viral burden. No quantitative viral-load variable is verified against the visits of the combined expression file. No participant-level data were added.

## 2026-12-27.2 · Check controlled infection reports for repeated observations

- Prioritize [three original reports](catalog/controlled-quality.md) with independently checked participant counts, study attribution and evidence of repeat contributions. Keep the observations separate. Check public workbooks for two reports. Keep a denominator discrepancy visible for the third. Reporting quality alone cannot establish low risk of bias.
- Triage all [33,709 citation keys](catalog/controlled-screening.csv). Review 3,151 in pairs at the preliminary stage and 692 in detail, including 566 escalations. [Nine leads](catalog/controlled-candidates.csv) warrant attention, but none establishes a new higher-confidence cohort.
- Reassess [213 earlier disagreements](catalog/controlled-conflicts.csv), including all 27 third-panel follow-ups. Nine support individual follow-up during the controlled infection period, 145 fall outside scope and 59 remain uncertain. Resolve the identity checks without overwriting the earlier ledgers.
- [Replay the frozen searches](catalog/controlled-benchmark.md) on 71 nominations after deduplication. Discovery found all 16 infection-only reports coded as original contributions, three secondary analyses and four separate sequential reports. All 19 had a prior family link. The independent test remains unfilled. Preserve the missed preprint separately from its later published version.
- Publish the [offline guide](catalog/controlled-quality.html), [audit trail](docs/controlled-audit.md) and checks for reuse of reviewed publications, versions and known families. AI agents made the judgments. No human signed off.

## 2026-12-27.1 · Trace references and citing reports on a third panel

- Freeze the [comparison plan](docs/citation-test.md) and repeat citation retrieval from 1,009 starting publications in both directions using iCite and Europe PMC. Retain the original 48 queries and all prior screening decisions.
- Assess [1,015 independently sampled reports](docs/citation-audit.md) in duplicate with AI reviewers. Lock 2,083 readings before scoring. [Combined retrieval](catalog/citation-benchmark.md) rose from 62/65 to 65/65 and from 23/26 to 26/26 outside identified seed families. All three gains were pre-1990 vaccination reports. The panel had no eligible controlled infection report without prior vaccination.
- Publish the [offline queue](catalog/citation-queue.html) and [27 follow-ups](catalog/citation-follow-up.csv). Prioritizing two or more distinct seeds leaves 7,814 of 33,709 unassessed records. Retain single links because they accounted for six earlier recoveries.
- Preserve exact historical scores. Withhold disputed aliases, propagate earlier family links, protect all three source pools against reuse and separate later refreshes from the dated [replay](docs/search-validation.md#replay-the-citation-comparison).

## 2026-12-26.29 · Expand discovery and test it on a second panel

- Keep all 46 original queries and make both broader vaccination searches routine. Repeat [all 48 searches](docs/search-validation.md#current-routine-search) and reconcile 14,114 database keys to the main and additional screening ledgers. Eligibility and previous decisions stay unchanged.
- Freeze three [independent source frames](docs/expanded-sources.md) and 699 paired readings before scoring. The new [benchmark](catalog/expanded-benchmark.md) found 100 of 112 eligible reports, up from 18 of 112. This misses the 95% target. The controlled infection and sequential groups contained only three reports and one report respectively.
- Preserve the original 7 of 73 and the separate recovery of 72 of 73 on known material. Publish [the 12 misses](catalog/benchmark-misses.csv), [screening discrepancies](catalog/benchmark-follow-up.csv), [vocabulary checks](catalog/benchmark-clauses.csv) and source sensitivity by era. Seed future comparison registers with both entire pools.
- Add a pathway and period comparison to the offline catalog. Check the filtered follow-up download and both query exports. Reproduce the [new scores offline](docs/search-validation.md#replay-the-expanded-comparison).

## 2026-12-26.28 · Summarize the evidence and compare the repeat retrieval

- Link the [executive summary](catalog/overview.md) to the current record decisions, trace all six explicit follow-up records with a reproduced denominator and report the [status of the seven work packages](docs/work-packages.md).
- Preserve the [second retrieval](catalog/availability.md#did-the-same-requests-return-the-same-evidence) and strict comparison failure. Twelve positions changed in seven Crossref searches. No selected source or citation changed. Check each capture separately and preserve the original eligibility votes.
- Close HTTP error responses during metadata retrieval. Verify that a retry or an unavailable result releases its response while preserving the failure status and number of attempts.
- Label the [second stage](catalog/selection-flow.svg) by the evidence available. Distinguish assessed sample rows from the additional vaccine rows that lack an appraisal.
- Rebuild both components of the [local collection](docs/host-collection.md) and verify the full combined file twice. Only the software, public metadata and aggregate checks are in the repository.

## 2026-12-26.27 · Trace additional evidence for the unresolved records

- Check alternate identifiers and public text for 251 PubMed and four DOI records. Reconcile three exact preprint links and two DOI aliases. Check 247 ranked or DOI candidates against six citation fields and preserve partial matches separately.
- Reconstruct [39 AI readings](catalog/availability.md) on 18 files across two batches. Two records supported all three questions. One registration already shares a POLIS ID with a selected paper. The 1936 paper remains unlinked. Preserve all original decisions and [show the remaining checks](catalog/unresolved-evidence.csv) for all 461 unresolved records.
- Make the later evidence visible in the offline catalog and provide [replay and repeat commands](docs/update.md#verify-the-availability-review). No source text, outcome values or participant details are included.

## 2026-12-26.26 · Verify the P0024 symptom workbook and resolve a collection overlap

- Trace the [two Figshare citations](catalog/symptom-coverage.md) to one workbook and reproduce the structural counts using its original bytes and a second live retrieval. Keep the unversioned citations and versioned source links, publication correction, estimated trial enrollment and paper subset distinct. Distinguish the DOI license fields from the empty API fields.
- Add [offline and online checks](docs/update.md#verify-the-symptom-workbook) for the aggregate, links and input digests. Keep all original scores and participant labels outside Git. The host expression files and original decisions are unchanged.

## 2026-12-26.25 · Distinguish individual follow-up from serial group observations

- Read the same 178 files against a [narrower question](docs/repeat-evidence.md). Two AI agents judged each file separately and a third resolved the 16 differences. [Of 55 conservative records](catalog/repeat-evidence.md), 14 document individual follow-up and ten a paired comparison. Both initial readers supported 19 of the 24. Six of the 24 also have a retained repeated-participant count.
- Group the conservative records under [40 POLIS IDs](catalog/controlled-index.md) and the 24 with explicit repetition under 18 of them. Add filters for the supporting evidence and agreement between the first two readers. Explain [five overlapping reports](docs/reconciliation.md). Preserve all previous decisions and identical text flags.

## 2026-12-26.24 · Start with the conservative selection and test the correction process

- Open the offline catalog on the [infection evidence](catalog/phase-review.md). Label the initial inventory and link [every POLIS ID](catalog/all-records.csv). Show how much material was available at the second stage. The separate phase check supports P0780 and sets P1052 aside. Both initial readings remain visible.
- Add single-record title appeals to the [contributor workflow](CONTRIBUTING.md#recheck-a-title-exclusion) with checks for stage, role, duplicate assignments, local forms, adjudication and withdrawal. No live votes were edited.
- Correct the date of the first AI reading to 24 December UTC for the 23 December search. Update the [refresh instructions](docs/update.md) and require the follow-up search comparison to report changes even when totals agree.

## 2026-12-26.23 · Reconcile the two local host files and preserve historical assignments

- Add a private [collection builder and verifier](docs/host-collection.md) for 5,541 observations from 19 series on 38,227 human Gene IDs. Release [per-series counts](catalog/host-collection.csv) and [aggregate checks](catalog/host-coverage.json). Distinguish unmeasured genes, missing values and measurements on the original scales. Publish no sample mappings or values.
- Report 417 rows with paired support in the first file. None meet all six appraisal domains or pass the conservative infection check on both the deposit and the report. The vaccine supplement has 1,266 rows without a paired assessment. Preserve the study and reuse limitations.
- Keep the phase assignments reproducible when earlier decisions are reopened. Restore registry mentions in seven phase records, check possible links across the full registration index and show positions for notices without PMIDs. Recognize two legacy publication type labels. The conservative 55 and narrower 51 records are unchanged.

## 2026-12-26.22 · Check controlled infection evidence by period and recover unlinked notices

- Two AI reviewers assessed [178 records](catalog/phase-review.md) and a third settled 21 differences. Of 110 earlier supported infection or sequential records, 78 also passed the population check and 55 passed all conservative checks. Of those, 40 link to 25 existing catalog addresses. Separately, excluding all addresses with multiple registrations leaves 51 records.
- Preserve [all four judgments and citations](data/review/history/2026-12-26.22/phases/readings.csv), identical extracts, missing evidence and disputed study links. Of 20 earlier sequential records, six support follow-up in both periods, 11 in the infection period alone and three in neither. The conservative set retains three with both periods supported.
- Correct an omission in the [publication check](catalog/publication-status.md). Include 110 index references lacking a linked PMID. The number of flagged records rises from 405 to 502 and all 14 suspensions remain. Assess 11 further corrections and preserve the original decisions. Restore citation-level registry mentions for earlier papers and check European registration numbers separately.

## 2026-12-26.21 · Complete the additional bibliography and retain the original decisions

- Reconcile [20,925 new readings](catalog/additional-review.md) on 10,149 publications, including 627 adjudications. Retain the 343 earlier external pairs outside the main ledger. Of 474 eligible publications across those two groups, one was retracted. The 473 [provisional addresses](catalog/additional-inclusions.csv) comprise 471 vaccine reports and two controlled infection reports.
- Separate [149 earlier overlaps](catalog/additional-comparison.csv) into 119 comparable decisions and 30 unavailable originals. Preserve the [7 of 73 search result](catalog/reference-coverage.md), all later corrections and the original screening flow.
- Flag the 338 new PubMed records with no source abstract separately from the 1,515 where the passage selector retained no sentence. Verify the [source files and readings](docs/additional-records.md) and publish the [phase assessment plan](docs/challenge-phases.md) separately from results.

## 2026-12-26.20 · Reconcile additional publications and check retractions, corrections and versions

- Identify [11,409 publications](catalog/additional-sources.md) across the two follow-up searches and earlier bibliographies. Preserve 917 main matches, 343 earlier external pairs and 10,149 new assignments. Reproduce both the original 492 files and all new masked files from local source responses.
- Check [13,602 distinct PMIDs](catalog/publication-status.md). Suspend 13 retracted publications and one additional report with an expression of concern. Preserve the earlier votes. No suspended record appears among the 358 supported records.
- Add [notice findings](data/review/history/2026-12-26.20/publication-status/impact.csv) and filters to the catalog and exports. Retain historical FLU010 values C026 and C027 as provisional while the effect of a correction is unresolved. The notice affecting C045 concerns an affiliation.

## 2026-12-26.19 · Report the frozen comparison and preserve the follow-up searches separately

- The original [combined search](catalog/reference-coverage.md) located 7 of 73 eligible comparison reports. All seven were screened and included. No era reached the proposed target. There is no indexed controlled infection report in this comparison.
- Preserve the [66 misses](catalog/reference-misses.csv), every search route with a usable publication identifier and the effect of source concentration. Replay the dated comparison against the digest saved before scoring.
- Record a [retrospective addition](docs/supplementary-screen.md) and two [matching search captures](catalog/reference-recovery.md) of 11,122 unique PMIDs. The revised terms located 65 known misses. No inference about independent performance follows. Keep the original panel, score, screening and participant data unchanged.

## 2026-12-26.18 · Show the later evidence on the shortlist and lock the reference panel

- After a further independent review, [withhold two subset counts and two fields in a report with conflicting registry IDs](docs/count-scope.md#checks-against-earlier-claims). Of 358 supported records, 50 retain a receipt count, 31 a repeated-measurement count and 22 both. Show provisional IDs and shared registrations.
- Place [later checks and paired sample counts](catalog/shortlist.md) alongside the original shortlist and add browser filters. Report the evidence and reviewers shared between the deposit and publication, parent-study uncertainty and registration checks.
- Lock the [external bibliography](docs/reference-sources.md) before comparing it to the search. Two source selectors found 889 entries. Two other agents read the 492 selected publications and a third resolved 52 differences. The 73 eligible reports outside previous work include one controlled infection report. The sample falls short of the overall and early-era goals.

## 2026-12-26.17 · Compare the sources in one place

- Combine the original source inventory, supplement, primary public listing plan and supported repository records into [one table](catalog/host-inventory.csv) with 38 entries. Show measured rows separately from paired support, open listings and reuse decisions.
- Add **Host data** to the [offline catalog](catalog/index.html#files) with filters, live totals for the separate files and a CSV export. Make sorting available on small screens across the catalog.
- Record the [plan for the external bibliography check](docs/reference-test.md) before assembling reference lists. The existing searches, decisions and counts stay unchanged.

## 2026-12-26.16 · Check additional vaccine releases and document the limits of their links

- Audit all nine supported vaccine GEO records outside the first source inventory. Keep [1,266 rows from six series](catalog/host-extension.md) in a separate private file. The public manifest covers 14 inputs. Withhold three series and 13 other rows without a repeat.
- Preserve distinct [citation, accession, registration and title evidence](catalog/host-extension-links.csv). No assignment to a report follows from those links.
- Check column keys, unit and time handling, gene mappings, workbook dimensions and complete read-back. Independent AI reviews of the public links and technical checks resulted in two more title leads, numerical bounds, corrected visit handling and clearer distinctions for unassessed evidence.

## 2026-12-26.15 · Withhold counts with unresolved population scope

- An independent AI review of the [count audit](catalog/denominator-checks.md) found that the same number can describe different groups. Withhold 14 additional records with ambiguous study or registration links or unresolved deposit coverage. The [export rule](docs/count-scope.md) retains 53 records with a received count, 32 with a repeated count and 24 with both.
- Expose the later group check for all 358 previously supported records. Four readings indicate another pathway, 35 indicate mixed groups and 17 leave the group unclear. Preserve the original votes and the historical pathway when records reopen.
- Check direct evidence references, require the audit version, compute current front-page totals and test the new filters and exports.

## 2026-12-26.14 · Check both population counts against independent readings

- Record [two new answers per record](catalog/denominator-checks.md) for all 358 supported records and 60 additional cases. A separate agent resolved 41 differences involving 24 group disagreements. Keep the 877 readings and 6,148 evidence references.
- An exact match for the same exposure is required to display an earlier count. This retains 66 records with a received count and 36 with a repeated count, including 27 with both. Do not combine overlapping reports. The earlier archive, record eligibility and diagnostic status stay unchanged.
- Check publication and withdrawal of counts with tests of group assignment, inconsistent numbers, invalid references, duplicate votes, reopening and agreement locks.

## 2026-12-26.13 · Correct attribution and verify the basis of each comparison

- Separate five nonmembership registration references from study counts. Mark references outside a paper’s selected group, and withhold mixed totals for P0092 and the P0101 paper. Preserve the underlying structured readings. Add [306 publication links](catalog/publication-links.csv) as citations with direction.
- Keep both candidates for E-MTAB-13041. The host appraisal export now has 21 pairings. A positive comparison based on the deposit and a companion collection cannot demonstrate consistency with the specified report. Requiring both pointers leaves 1,581 sample rows before the additional eligibility comparison and 417 afterward. No expression value changes.
- Respond to the [independent AI search review](docs/search-peer-check.md). Bind future evaluations to the query definitions and UTC date. Guard against known historical and vaccine examples entering a benchmark.
- Define the [independent population check](docs/denominator-review.md) before readings of the revised files. Keep the earlier comparison and additional cases distinct.

## 2026-12-26.12 · Check the evidence for assignment, repeat measurements and direct observations

- Apply the [rules fixed before these readings](docs/confirmation.md) to 754 records and six additional cases. Replay 1,520 readings and 80 adjudications of 83 differences. Preserve the earlier screening decisions and all diagnostic cases separately.
- Add the [narrower export](catalog/confirmed-records.csv) and offline filter. Of 358 supported records, 110 involve controlled infection. Unclear assignment is the most frequent reason for withholding support.
- Add a second private sample filter that reconciles to [both source decisions](catalog/host-confirmation.csv). The comparison leaves 507 rows. None has affirmative support for all six appraisal domains.
- Correct the [prospective benchmark](scripts/benchmark.py) to include vaccine discovery queries. Confirm retrieval of all 314 PubMed IDs found only by those queries. Preserve the historical development results and the date of original link tracing.

## 2026-12-26.11 · Distinguish submitted registry results from numeric observations

- Check every [advanced ClinicalTrials.gov record](catalog/trial-results.md) twice against the live study API. Both projections matched for all 232 records. Preserve UTC capture dates, last update, outcome counts, ordinal positions and SHA-256.
- Flag two records with posted result headings and no numeric measurement values in the returned tables. Keep unavailable measurements separate from an exclusion. No results text or numerical observations are exported.

## 2026-12-26.10 · Connect sample rows to the evidence for each source

- Add two readings of the eight record fields and six appraisal domains for P0101 and P0102. Resolve the one difference about possible overlap. Preserve the P0101 conflict over measurement type.
- Publish the [source comparison](catalog/host-sources.md) for 16 accessions and 20 proposed pairings. Keep all six judgments separate. The local build adds private sample-level filters and verifies each against the public totals.
- Define the [independent confirmation procedure](docs/confirmation.md) for all 754 records with retained fields and six additional cases before the confirmation readings.

## 2026-12-26.9 · Recheck eligibility and separate the fields used in descriptive summaries

- Publish [225 additional readings](data/review/history/2026-12-26.9/checks/readings.csv) of 85 title exclusions and 24 inclusions. Show all seven adjudications. The [follow-up analysis](catalog/rechecks.md) reports one possible miss, two disputed inclusions and 14 unresolved inclusions.
- Keep the original 771 eligibility decisions visible. The [filtered export](catalog/retained-records.csv) retains 754 records with released fields. The browser can filter and export the same set. A favorable eligibility check cannot restore disputed facts.
- Correct the two missing source group links in the private host matrix. Verify the original and rebuilt measurements, sample order and other annotations independently.

## 2026-12-26.8 · Replay two new readings of every title and summary

- Publish the [paired check](catalog/title-audit.md) of the 3,969-record frame. Preserve all original formal decisions. Keep the two practice samples separate and report undefined bootstrap estimates.
- Flag 85 earlier exclusions for more evidence. Report the nine formal inclusions for which both new readers would have excluded the title. These counts describe disagreement and cannot establish sensitivity.

## 2026-12-26.7 · Check Europe PMC records outside the search frame

- Publish [two independent AI readings](catalog/supplement-leads.csv) per unmatched title and abstract and retain every possible or uncertain lead.
- Compare the 15 flags with existing titles, a trial number and PubMed subject headings. The [separate report](catalog/supplement-leads.md) makes no changes to the formal frame or votes. A live recheck reproduced the original material digests and metadata comparisons.

## 2026-12-26.6 · Complete both rounds of the record review

- Reconcile two AI readings for each of 1,488 advanced records, including all 591 deferred vaccine records. A third agent examined differences in eligibility and extraction. See [decisions and agreement](catalog/review-findings.md), [unresolved evidence](catalog/follow-up.csv) and [public reading history](data/review/history/2026-12-26.6/assessments/readings.csv).
- Preserve the interrupted submissions that passed the checks. Replace only invalid or missing readings. Never count a provider stop as a judgment.
- Give each included report or resource a POLIS ID. Preserve the original 99 entries, add two linked groups and give unmatched records individual addresses. A shared identifier suggests a relationship to check.
- Add searchable citations, reviewer provenance, extracted fields and filtered CSV export to the offline [catalog](catalog/index.html). Reopening a vote withdraws the associated extraction.

## 2026-12-26.5 · Audit the initial catalog and its links

- Record two independent AI readings of 99 catalog entries, 21 groups and 71 proposed study and release pairings. A third agent assessed all 104 differing judgments. The [audit](catalog/appraisals.md) preserves each question, reading and public source location.
- Flag two conflicting identities and four conflicting comparisons. None of the packets could fully account for both selection and missingness relative to the proposed parent cohort.

## 2026-12-26.4 · Check 107 population claims

- Preserve the [initial and follow-up readings](catalog/population-checks.md) separately. Two AI readers matched 94 claims initially. A third reviewer settled two disagreements. Both readers revisited 13 claims after comparison with the original catalog.
- Correct the groups for C019, C032 and C053. Preserve the 33 versus 30 discrepancy for C041. The [offline catalog](catalog/index.html) can filter claims by the result of the check.

## 2026-12-26.3 · Local host data and public source audit

- Verify the [public series](docs/host-data-protocol.md) against 14 sample sheets. Thirteen have reliable matches for a subset of their samples. The local AnnData file passed a full read-back check of 4,275 rows and 38,227 gene columns.
- Separate observed gene coverage from mapped but entirely empty features. Withhold an unlinked deposit and one inconsistent seven-visit label. Keep the input digests and sample flow public. Keep individual rows, source labels and measurements local.

## 2026-12-26.2 · Search repeat and second-round plan

- The [repeat](data/review/run.json) matched all 46 strategies and 3,709 database identifiers. Preserve the original 23 December search, the unsuccessful certificate check, the successful comparison and a new [supplementary capture](data/review/history/2026-12-26.1/supplement/run.json).
- Extend review to the [591 records reserved for a second round](docs/review-extension.md). No changes to eligibility, the challenge-first reading order or the search denominator. Remove two obsolete scope questions.
- Define the [local host-data collation](docs/host-data-protocol.md) separately from the public evidence map. Participant data stay local.

## 2026-12-26.1 · Resume the interrupted AI review

- Record [protocol 1.4](docs/protocol.md) and the [handoff rules](docs/review-continuation.md) before replacement readings. Keep the same scope, evidence files and decision rules. The original run stopped with 1,116 submitted answers. An attempted or invalid submission cannot count as an eligibility decision.
- Identify every reviewer by provider, model and role. No human votes, specialist approval or reuse clearance are implied.

## 2026-12-25.3 · Second reviewer replaced before its first vote

- The second reviewer of full evidence is now Anthropic Claude Sonnet 5.6. An OpenAI model was planned for this seat and never started in two attempts. All agents at this stage therefore come from one provider and can share errors. The [reviewer list](data/review/reviewers.csv) and [protocol](docs/protocol.md#independent-screening) say so.
- Batches for the agents are now balanced by text length. At this point the first reviewer had started reading and the second had not. No vote is published yet.

## 2026-12-25.2 · AI agents act as the reviewers

- Adopted [protocol 1.3](docs/protocol.md). The review owner decided on 25 December: “Have agents act as the reviewers.” Agents take both reviewer seats and the third seat. [Every agent is listed](data/review/reviewers.csv) with its model and instructions. **No person has checked their decisions.**
- Any influenza vaccine that a study gives now counts, including H5N1 and chimeric vaccines, labeled by type. Protocol 1.2 had left this open.
- The two AI readings of titles and summaries became the first stage of the review. Of 3,969 records, 2,481 are excluded and 1,488 advance. The [answers for every record](data/review/title_screen.csv) are public. This rule was adopted after the answers were known.
- Of the advanced records, 897 go to full evidence in this round: controlled infection, assigned vaccines with a possible repeated host profile, and unclear exposures. Another 591 vaccine records with conventional outcomes wait for a later round.
- Published the [instructions for full evidence](docs/agent-review-instructions.md) before any agent voted on it. Added software that collects one evidence file per record and finds every quotation again in its source.
- The limit of 50 readings applies to people only. Nobody has used it.

## 2026-12-25.1 · Focused review of challenge studies

- Adopted [protocol 1.2](docs/protocol.md). The team limit is 50 human readings. Eligibility still follows the 23 December amendment. The earlier large audit and its recall target are retired. Selection is targeted and sensitivity is unknown.
- A listed report that both AI readers advanced goes straight to full evidence, without a human first screen. No AI answer includes or excludes a record.
- Retained the 46 searches and 3,969 source records from 23 December. Recounted 1,999 pairs of follow-up AI readings. Documented the 14 possible challenge records without catalog links and checked 14 public sample sheets.
- Added a [reading order and source notes](catalog/shortlist.md) for nine controlled infection reports and four assigned vaccine reports. They need 26 independent readings, and 39 at most. The build stops if a controlled infection entry with an open primary dataset is missing from the list. The offline catalog opens on this list. The review queue still holds 3,969 records, and the catalog 99 preliminary records, 56 releases and 107 population claims. No independent vote, new study ID or file permission was inferred.
- Corrected the participant key for [GSE175551](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE175551). Its patient number restarts in the infected and uninfected groups, so the seven numbers cover 12 sample codes. The paper's paired analysis also has 12 people. See the [correction ledger](data/review/corrections.csv).
- Clarified one eligibility rule. At least one host measurement must follow the infection, as it already had to follow an assigned vaccine. Marked an open question for the owner, whether H5N1 and chimeric vaccines qualify.
- Added private offline reviewer forms that link each report's public series and trial, bounded assignments, a public aggregate audit and a separate search version. Readers can fetch text for the listed reports alone. Future PubMed retrievals also handle book records. Human roles, registration, full evidence appraisal and data collation remain outstanding.

## 2026-12-23.1 · Unified POLIS IDs and assigned influenza vaccination

- [Protocol 1.1](docs/protocol.md) adds trials where influenza vaccination itself is the assigned challenge. The same people must contribute repeated host outcomes. Separate subsequent controlled infection and exclude natural experiments and observational vaccination. [Amendment, searches and examples](docs/vaccination.md).
- Migrated 95 catalog IDs to a single four-digit sequence without reusing the gap at P0009. Removed the source-based grouping, retained the [old ID lookup](data/review/legacy_ids.csv), and credited HR-VILAGE through the [original subset crosswalk](data/review/hr_vilage.csv). Earlier audit files preserve the identifiers they tested.
- Added P0097 through P0100 as preliminary vaccine-only records with [assignment and outcome locators](data/review/vaccine_evidence.csv). Three GEO listings join the worklist. Reopened the scope question for the ECLIPSE protocol and older vaccine groups. No reviewer decisions or file permissions are implied.
- Two captures agreed on the 46 strategies. The [change ledger](data/review/history/2026-12-22.2/to-2026-12-23.1.csv) records additions and query membership. Traced [linked publications](data/review/vaccine_links.csv) and flagged [214 earlier triage records](data/review/reassessment.csv). The [queue](catalog/screening.csv) now holds 3,969 distinct source keys, all pending.
- Defined [25 population labels](catalog/populations.md) for 107 claims and added a searchable population table to the offline catalog. Clarified [controlled access](data/README.md) and [review responsibilities](data/review/README.md). Added deterministic batch exports and a count of outstanding readings by stage.
- Proposed an [AI first reading](docs/ai-screening.md) of the queue. This proposal was superseded on 25 December. On 24 December UTC two AI readers read 3,964 of the 3,969 records with [fixed instructions](docs/ai-screening-instructions.md). Both advanced 1,205. The rule set aside 1,965 that both excluded and no safeguard held back. A person reads the other 799. Each human reader would read 1,199 records on a blinded worksheet: those 799 and two random samples that test the agreed answers. About 200 further readings follow the audit, and if the check fails the total is 2,864. The [run record](data/review/history/2026-12-23.1/ai-screening/run.json) publishes totals, the instructions and digests. Record-level answers and the tables of answers by reader, of causes and of sources stay private until the audit. The answers were combined four times. Four reviews of the design by AI agents, and two checks of the changes that followed the fourth, led to stricter routing and to samples whose order follows from the answer table. They also led to marks in the run record that fix the samples and the readers from the first worksheet, to human decisions that are sealed by their digest before anything is counted, and to a check that every file git does not ignore is committed before each of those steps. No worksheet has been written. No AI answer is a reviewer vote and the decision ledger is unchanged.

## 2026-12-22.2 · Search and evidence quality amendment

The [work plan assessment](docs/plan-review.md) preceded implementation. This is a public evidence map under protocol 1.0. No eligibility criterion changed, no independent decisions were supplied and no permissions were granted.

- Grouped six queries explicitly with the same terms and IDs. Reconciled 42 searches across seven sources, 4,384 query matches and 3,208 distinct database–identifier pairs. [Membership changes](data/review/history/2026-12-22.1/to-2026-12-22.2.csv) comprise 307 additions, one removal and 77 changed memberships. [Strategy changes](data/review/history/2026-12-22.1/strategy-to-2026-12-22.2.csv) and the [second capture](data/review/history/2026-12-22.2/replication.json) document the amendment. All identifier sets, translations and definitions agreed on replay.
- Preserved [PMID 43130251](https://pubmed.ncbi.nlm.nih.gov/43130251/) from the first search as a prior-search route. It still resolves. Replaying the unchanged pm1 lost this identifier too. An ID-restricted search matched without the animal-only exclusion and failed with it. PMID 4554123 moved from supplementary-only retrieval to a search hit.
- Compared first-page totals across registry and archive pages. PRIDE uses its response header and DataCite uses cursor pagination. Missing totals, duplicate identifiers, stalled retrieval and changed denominators fail capture.
- Published the [AI disclosure](docs/ai-and-governance.md), formal review status and [48 dated dispositions](data/review/corrections.csv). The 95 preliminary records remain stable. The revised queue has 3,289 distinct record identifiers including 81 outside the structured searches. The ENA and BioProject references to PRJEB62868 share one identifier with two discovery routes.
- Attached source locations to 96 population claims. Corrected study denominators and registration links. Kept conflicting protocol codes and overlapping analysis populations separate. Six EU cross-registrations share sponsor codes with existing trials.
- Rechecked 230 cited PubMed entries and 109 registry records. No selected metadata fields changed. [Correction and update notices](data/review/notices.csv) require separate evaluation.
- Reconciled [21 repository totals](data/review/resource_totals.csv), [11 full-text references](data/review/report_aliases.csv), [selected report claims](data/review/report_checks.json) and [three upstream revisions](data/review/history/2026-12-22.2/versions.json). Added exact input headers and dated checks for aliases and evidence links. The offline status flags the unconfirmed FlowRepository listing.
- Added three comparator records, for 53 resources in total. The worklist retains 15 current or previously reported public primary listings. Added a [permissions ledger](data/review/access.csv) and [aggregate metadata comparisons](docs/metadata-audit.md) for six HR-VILAGE subsets and six other series. Aligned the BioStudies counts with the source’s sample unit. Assay and run counts need separate evidence.
- Added the [v2 draft](docs/protocol-v2-draft.md), [relationship table](catalog/relationships.csv), [scope worklist](catalog/scope-triage.csv), [record flow](catalog/selection-flow.svg) and local practice, screening, reopening and appraisal tools. The owner retained protocol 1.0 eligibility and separate tracking of broader leads. Consenting names and formal judgments are pending.
- Added [independent validation tools and supplementary search evidence](docs/search-validation.md). Kept the two exploratory attempts outside the queue. The three known DOI references were retained as supplementary leads, including the Lan collection. The 103 exposed development references and known examples cannot count as independent validation.
- Published the [curation comparison](data/review/history/2026-12-22.2/curation.csv), [source and update checks](docs/verification.md), [fault-test results](docs/fault-testing.md) and [reporting gaps](docs/reporting.md). The proposed 80% target was missed in both fresh draws. A subsequent term worklist provides review prompts without changing labels or scores. `make verify-edition` reproduces the offline checks.

## 2026-12-22.1 · First public evidence map

This edition establishes the public baseline for protocol 1.0. The study map was assembled before formal independent screening. The numbering of stable record IDs is intentionally nonconsecutive.

- Curated 95 evidence records, including 46 documented study records. Nine of these have explicit wild-type wording, 36 need verification and one has a definition conflict. None of these labels is an independent inclusion decision.
- Linked 50 resources, 80 population claims and 369 source records. The 19 primary dataset listings include 15 with public listings, two managed resources, one registration route and one with file terms unresolved.
- Captured 42 queries across seven sources, with 3,988 query matches and 2,902 distinct database–identifier pairs. The queue adds 57 supplementary identifiers. All 2,959 records await independent screening.
- Checked 109 ClinicalTrials.gov records, 230 cited PubMed entries, the 12 GEO series and the pinned HR-VILAGE study metadata. The four-group GSE73072 aggregate audit reconciles 1,700 influenza observations. No individual identifiers, assay matrices or source archives are distributed.
- Added reproducible catalog outputs, independent reviewer worksheets and reconciliation, a priority worklist, public methods and manual update instructions.

### Search refinement before baseline

The first run returned 2,886 distinct pairs. PubMed flagged 12 phrases in four queries. Replacing those phrases with zero-distance proximity added 16 identifiers and changed query membership for 28 existing identifiers. No prior hits were lost. Two of the 16 new identifiers were already captured by supplementary routes.

The [pilot snapshot](data/review/history/2026-12-22-pilot/run.json), [warnings](data/review/history/2026-12-22-pilot/phrase-warnings.json) and [identifier changes](data/review/history/2026-12-22-pilot/to-baseline.csv) preserve the audit trail. The final manifest also records NCBI’s translated queries. A second full run on 22 December reproduced all revised query memberships and translations. No earlier search is added to the final totals.

### Open work

Arrange independent search critique and consented review of the [focused reports](catalog/shortlist.md). Confirm study identity, eligibility, public reuse terms and visit maps before collation. See the [plan](docs/open-data-plan.md).

For subsequent entries, give the version, dates, protocol amendments and rationale, old and new retrieval totals, record changes, status of screening and adjudication, source or rights changes, affected products, reviewers and unresolved issues.
