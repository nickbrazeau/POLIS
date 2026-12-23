# Which parts of the December work plan should POLIS adopt?

**Decision before implementation · 22 December 2026**

Reviewed against [edition 2026-12-22.1](https://github.com/nickbrazeau/POLIS/tree/7331845d3cd267d16ee17632abd58110eb8cf95c). This assessment was made by OpenAI Codex after the seven work packages were filed. It is a technical and methodological review. A human search specialist and the study reviewers still need to examine the work.

**Proceed with corrections and reviewer preparation. Keep POLIS an evidence map.** The strongest findings in the Claude audit are the empty decision ledger, incomplete public status, ambiguous queries, latent pagination errors and the need for claim-level evidence. The proposed numerical gates cannot certify an exhaustive review, establish study identity or grant reuse rights. The current eligibility rules stay in effect until an amendment is agreed.

**Update on 23 December.** This critique records the earlier decision. The owner subsequently approved [protocol 1.1](protocol.md) to include assigned influenza vaccination with repeated host measurements. The [change record](vaccination.md) describes the reassessment before formal screening. The broader set of leads remains separate.

## What the evidence actually shows

| Baseline check | Finding and consequence |
| --- | --- |
| Rebuild | `make check` reproduced all 10 products and passed 45 tests. Reproduction verifies the transformation. A coherent error in source data can survive it. |
| Selection | 2,959 database–identifier pairs were pending, with zero votes and zero formal inclusions. Preliminary search, curation and triage happened. The statement that none of the method ran goes too far. |
| Scope evidence | 27 of 46 documented records use only registry evidence **in the scope field**. All 46 have publication citations elsewhere. A keyword or the absence of that keyword cannot settle an eligibility decision. |
| Record audit | The three follow-up tables cover 40 records and 238 selected claims. They contain 179 correct, 47 incomplete, 9 unverifiable, 2 unsupported and 1 incorrect judgments. P0076, P0077 and P0096 are outside that set. These are AI assessments of selected claims, with no population accuracy estimate. |
| Search syntax | Six clauses mix AND and OR in one group. Five alternate groupings affected membership in the audit. The intended grouping is a methodological choice. Keep an explicit record of that choice and of any losses. [PubMed evaluates left to right](https://pubmed.ncbi.nlm.nih.gov/help/). |
| Pagination | With page size one, ClinicalTrials.gov returned a total on the first page only. A live PRIDE control returned 26 items with 213 reported. A synthetic ArrayExpress response shrinking from four to two was silently accepted. Require stable totals, unique identifiers, progress and a reconciled final count. These failures do not establish that the original 42 captures were truncated. |
| Fault tests | Recounting the audit log gives 99 single faults and two separate controls. Of 73 data faults, 18 triggered validation, 12 failed tests and 2 crashed with missing keys. The other 41 passed. Report crashes separately from intentional rejection. A changed checksum is a change detector, never evidence of scientific error. |
| Public data | Six HR-VILAGE subsets occupy **three** GEO series. Six other documented records link to a primary public listing outside those subsets. These records can share a release and include unresolved scope. The proposed estimate of eight poolable studies is unsupported. |

## Why the proposed gates need revision

### Search performance and coverage

The audit list contained 108 rows for 103 distinct PubMed IDs. A separate PubMed lookup agreed with the year and normalized title prefix for each ID. The identifiers include methods papers and other material outside the proposed scope. They are useful for **development regression tests**. They are already exposed to the people designing the searches.

| Publication era | Distinct IDs | Discovery | Any PubMed query | Any queue route |
| --- | ---: | ---: | ---: | ---: |
| Before 1990 | 43 | 23 | 25 | 29 |
| 1990–2009 | 22 | 15 | 21 | 22 |
| 2010 onward | 38 | 30 | 30 | 32 |
| All | 103 | 68 | 76 | 83 |

Three of the six additional 1990–2009 IDs also appear in the topic follow-up query. Removing only the author query would lose three of these IDs, not six. Retain targeted routes separately and test their incremental yield. Count a database hit independently of a citation deliberately placed in the queue. A few negative archive probes cannot establish that little is missing.

For validation, a separate team should assemble and adjudicate eligible references independently of these results. Separate study families and companion reports between development and validation. Freeze the eligibility evidence, sampling frame, version and a digest before revealing test outcomes. Count search misses against indexable items and report coverage failures separately. Never count supplying a benchmark identifier as a successful retrieval. If the test is used for tuning, reserve a new evaluation set.

The proposed targets of 90% discovery and 95% combined retrieval are local goals. With 95 successes in 100 independent trials the exact two-sided 95% binomial interval is 88.7–98.4%. Even 25 out of 25 in one era has a lower bound of 86.3%. Neither result establishes a 90% lower bound across eras. A purposive list or clustered reports also violate simple sampling assumptions. Report numerator, denominator, study-level coverage, misses and limitations. A source count alone does not measure incremental coverage. Use [PRESS](https://www.cda-amc.ca/press-peer-review-electronic-search-strategies) for specialist review and [PRISMA-S](https://www.prisma-statement.org/prisma-search) for reporting.

### Scope, screening and extraction

- Keep the broad inventory separate from arm eligibility, availability of molecular measurements, accessibility and permission. The proposed before-and-after rule would exclude some repeated post-baseline observations allowed by protocol 1.0. Availability can change without altering scientific eligibility. Mixed, planned and unresolved records require explicit states.
- Record the exact source supporting each scope claim. Shared terminology, a registry label or a common name does not justify inheriting a determination. Preserve conflicting evidence for human adjudication. Never require every uncertainty to disappear.
- Pilot on common records before formal screening. Analyze the random and enriched strata separately. Show the full decision table, positive and negative agreement, κ with uncertainty and reasons for discordance. A single disagreement concentrated in one criterion can breach a 50% rule. Review its substance before repeating calibration. An agreement score cannot detect two reviewers making the same error.
- Preserve two human decisions under the current [protocol](protocol.md). An AI retaining 97 of 100 eligible examples still misses three, with an exact 95% interval of 91.5–99.4% for retention. Reusing the search benchmark also leaks information. Follow [Cochrane selection guidance](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-04) and document [AI use and validation](https://www.cochrane.org/about-us/news/right-tool-right-job-deciding-when-not-use-ai-tool). No AI vote, inferred consent or invented sign-off.
- Require precise locators, versions and independent checking for material claims. The audit's 2 of 80 page citations are a narrow proxy. Six denominators already identify rows in a version-pinned metadata table. A row key and field can be better evidence than a page number. Preserve evidence lawfully, avoiding redistribution of abstracts, full text or sample records. Escalate any critical error in identity, counting or access even if a pooled error rate is small.

### Identity, provenance and reuse

A study family, a registry entry, a report and a release may have many-to-many links. Keep existing IDs stable while testing those links. Define denominators by source, population, episode and analysis. **P0088 is a counterexample** to a universal enrollment-to-analysis ordering. It reports 38 participants in the influenza subgroup and an analysis of 189 across both respiratory groups. Compare only explicitly nested populations. Apply the same discipline to publication, registration and start dates. The proposed 1930 cutoff has no basis in the current eligibility rules.

Run the source metadata audits in parallel. Candidate fields in titles and descriptions can resolve a metadata gap without proving identity or arm assignment. Repeated person–time pairs can represent distinct measurements. The audit's filename matching takes the first candidate when several are possible. Check cardinality in both directions and preserve unmatched and ambiguous rows. A matching name cannot establish byte identity. A public listing cannot authorize analysis or redistribution. Retain the [public contribution boundary](../CONTRIBUTING.md) and keep requests unsent until authorized.

## Revised order and closure evidence

| Work package | Proceed now | Requires additional evidence |
| --- | --- | --- |
| [WP0](https://github.com/nickbrazeau/POLIS/issues/1) | Disclose status and AI use. Write failing tests, repair capture, review changed IDs, document supported corrections. | Review of the edition and unresolved claims. Never treat the initial baseline as verified by assigning a tag. |
| [WP1](https://github.com/nickbrazeau/POLIS/issues/2) | Draft scope decisions, examples, governance and calibration materials. | Owner-approved rules, consenting people, completed calibration and dated registration of prospective work. Disclose earlier activity. |
| [WP4](https://github.com/nickbrazeau/POLIS/issues/5) | Add typed relationships, open questions and validation before large-scale extraction. | Human confirmation of identity, provenance and exceptions before merging records. |
| [WP2](https://github.com/nickbrazeau/POLIS/issues/3) | Check known items and log supplemental leads. Prepare independent validation and PRESS review. | Freeze a separate set before vocabulary redesign. Report independent results, source limitations and review of misses. |
| [WP3](https://github.com/nickbrazeau/POLIS/issues/4) | Prepare local reviewer material, extraction and appraisal tools. Reconcile record counts. | Real independent decisions, adjudication, checked extraction, report linkage and appraisal. |
| [WP5](https://github.com/nickbrazeau/POLIS/issues/6) | Test aggregate coverage and conflicts. Track unresolved permissions and missing evidence. | Dated use-specific decisions, documented linkage and independent verification before private collation. |
| [WP6](https://github.com/nickbrazeau/POLIS/issues/7) | Add reproducible checks and reporting crosswalks. Separate drift, implementation failures and evidence errors. | Named owners, review of each update, real maintenance history and an authorized release. A DOI or two successful jobs alone cannot establish a living review. |

[PRISMA-ScR](https://www.prisma-statement.org/scoping) and [PRISMA-LSR](https://www.prisma-statement.org/lsr) guide reporting for the appropriate product. They do not define a numerical certification rule. Keep the current map label until the relevant process and evidence are documented. Separate work that needs people, permission or elapsed time from checks that can run today.
