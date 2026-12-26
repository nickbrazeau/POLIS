# Where the second benchmark came from

**26 December 2026 UTC** · [Plan fixed before selection](expanded-test.md) · [Results](../catalog/expanded-benchmark.md) · [Repeat the checks](search-validation.md) · [Eligibility rules](reference-reading.md)

## Order of work

1. Lock the two wider vaccination searches alongside every original query. The [strategy record](../data/review/history/2026-12-26.29/validation/strategy-lock.json) identifies the planned terms, original inputs and reading rules. The first and second complete captures ended at 14:41:59 and 14:43:49 UTC. Both agreed on every identifier, membership and translation.
2. Three [AI source reviewers](../data/review/history/2026-12-26.29/validation/reviewers.csv) worked separately. Each had a pathway brief and the twelve earlier sources to avoid. They had no search terms, results, study list or screening decisions. They chose complementary public bibliographies, study lists, complete sections and one registry collection. The [source register](../data/review/history/2026-12-26.29/validation/sources.csv) gives the URL, boundaries, rationale, method and omissions. Selection closed at 14:58:02.
3. Identify publications and remove prior exposure before sampling. Lock the [assignments](../data/review/history/2026-12-26.29/validation/assignment.json) at 15:01:28. Two new AI readers worked in separate contexts with different orders. They saw only numbered excerpts and instructions. A third adjudicated differences. The [decision freeze](../data/review/history/2026-12-26.29/validation/freeze.json) at 15:11:00 preceded matching against either strategy.
4. Score each eligible publication once against each strategy, check its downstream decisions and only then test individual search clauses. The [known reports](../catalog/benchmark-known.csv) served as a separate diagnostic. Every report in both source pools now counts as prior exposure for future tests.

The coordinator knew the map and coordinated the identifiers, evidence selection and checks without voting. All reviewers were AI sessions using the same model family. The workflow records what was assigned and when. A digest alone cannot establish who saw a result. The exercise was retrospective, without prospective registration or human review.

## From citations to a sample

| Frame | Source lists | Occurrences | Without verified identity | Distinct publications |
| --- | ---: | ---: | ---: | ---: |
| Controlled infection (I) | 10 | 281 | 10 | 183 |
| Assigned vaccination (V) | 10 | 723 | 58 | 628 |
| Vaccination then controlled infection (B) | 10 | 200 | 9 | 176 |
| Across all frames | 30 | 1,204 | 77 | 938 |

One publication can appear in more than one list. I01 and B05 independently used the same review section. One extraction counted a repeated citation twice. They represent a single source in the [omission analysis](../catalog/benchmark-source-effects.csv). All five distinct papers from that section had prior exposure. Source frames describe where readers looked. A report's pathway comes from the evidence in that report.

The [occurrence ledger](../data/review/history/2026-12-26.29/validation/occurrences.csv) retains every locator, including repeated citations and entries without a usable identity. The 77 unresolved entries include books, meetings, web sources and uncertain links. The I10 [registry capture](../data/review/history/2026-12-26.29/validation/registry.json) found 47 registrations. Of these, [27 had no qualifying publication link](../data/review/history/2026-12-26.29/validation/registrations.csv). The remaining registrations supplied one result reference and 28 derived references, all already represented in earlier work. These lookups contributed no retrieval credit.

The coordinator checked PMID and lowercase DOI against public citation metadata. PubMed supplied 920 identities. Crossref supplied 18 without confirmed PubMed indexing. [Publication records](../data/review/history/2026-12-26.29/validation/articles.csv) include year, provenance, evidence digests, alias checks, family assignment and sampling ranks. Grouping connected exact identifiers, named registries and explicit source study blocks across the whole resolved frame before any selection. The [prior register](../data/review/history/2026-12-26.29/validation/development.csv) includes all 708 publications from the first external pool, even those never read, plus earlier documented examples and related registrations.

The prior check removed 234 direct publication matches and five more linked by family. Of the direct matches, 61 had been left unsampled in the first pool. The 699 remaining publications formed 697 provisional families. All fit within the cap of 220 per frame and era. Selection followed the fixed hash order. No draws were repeated or extended. Prior screening alone did not disqualify a paper because that would preferentially select misses.

An independent audit restored earlier within-list study blocks and found no additional exclusion. The initial registry parser omitted EudraCT-formatted numbers. A check against the seven linked EudraCT identifiers found no newly exposed selection. Only 14 of the 112 eligible publications carried a registry identifier in the captured citation fields. Undocumented family links, naming variation and incomplete indexing can still hide related publications.

After scoring, we checked both pools against the earlier registry audit and the original citation records. The earlier audit supplied 16 additional links on 15 publications. The [identity check](../data/review/history/2026-12-26.29/diagnostics/identity.json) adds one more registration and two DOI aliases. For both DOIs, Crossref agreed with PubMed on normalized title, year, volume, issue, first author and first page. All three affected reports were outside the eligible set. Repeating the exposure check with the added links retained exactly the same 699 reports, 697 provisional families and 111 eligible families. Future comparison templates include all of these links. The frozen inputs and scores remain unchanged.

## How the readers judged the reports

The [packet register](../data/review/history/2026-12-26.29/validation/files.csv) and [line locators](../data/review/history/2026-12-26.29/validation/lines.csv) document which evidence was available. Of 699 reports, 583 had abstract excerpts, 61 had title-level evidence and 55 had only type or availability information. Where the main citation lacked a usable abstract, the coordinator verified identity and year before using 22 OpenAlex abstracts and one Crossref abstract. These are limited excerpts. Article text and private working files are outside the repository.

Two independent readers applied the [same standard](reference-reading.md) used in the original exercise. Each positive judgment required separate references for study assignment and observed repeated host measurements in the same people. Incomplete evidence remained uncertain. Neither reader saw the source frame, earlier reading, search result or the other reader's vote. The adjudicator first read the material and then considered both anonymized opinions. Of 33 code differences, 21 involved eligibility and 12 involved a reason or pathway within an agreed decision. All 112 final eligible reports had abstract evidence.

The [detailed readings](../data/review/history/2026-12-26.29/validation/readings.csv) contain 1,431 votes including adjudications. The [scoring file](../data/review/history/2026-12-26.29/validation/panel.csv) records a third eligibility decision only on an eligibility disagreement. The [post-lock comparison](../catalog/benchmark-screening.csv) found 430 previously screened publications, 63 in the main ledger and 367 in the additional pairs. No fresh selection reused a first-panel decision. Overlapping evidence and shared model behavior can lead to correlated errors.

## Interpretation

All 112 eligible reports have confirmed PubMed indexing. That limits the test of auxiliary routes for older or unindexed material. The source selection was purposive and heavily weighted toward vaccination. One list, V04, supplied 41 eligible reports including seven of the 12 misses. Removing its 39 unique reports leaves combined coverage at 68 of 73. Removing any single source leaves the point estimate below 95%. The overall result cannot stand in for a precise infection estimate. One of the three infection-only reports has an earlier scope exclusion. The sole sequential report previously had insufficient material in the main ledger.

[Current search definitions](../data/review/history/2026-12-26.29/search/queries.csv) · [Memberships](../data/review/history/2026-12-26.29/search/hits.csv) · [Screening follow-up](../catalog/benchmark-follow-up.csv) · [Field guide](data-dictionary.md)
