# Retrospective review of retrieval and scoring

**26 December 2026** · [Strategies](../data/review/queries.csv) · [Search record](search-reporting.md) · [Validation plan](search-validation.md)

An additional OpenAI Codex session reviewed the public files at revision `f4ac2b0` without access to the private materials or outside sources. It examined the six topics in the [peer review brief](search-reporting.md#brief-for-independent-peer-review). The coordinator checked the findings against the files. This was a retrospective AI review. It supplies neither a human information specialist’s assessment nor an independent test of sensitivity.

## Which routes mattered?

The counts below come from a join on database and identifier between [search hits](../data/review/hits.csv), [source routes](../catalog/screening.csv), [retained records](../catalog/retained-records.csv) and the subsequent [narrower set](../catalog/confirmed-records.csv). A record appearing in either vaccine query is counted first. The other searches column then counts direct PubMed records outside that pair. The citation column is a subset of the no-direct-hit column. The pre-1990 rows are subsets of the rows immediately above them.

| PubMed records | Total | vp1 or vp2 | Other searches only | No direct hit | Of these, GEO or registry citation |
| --- | ---: | ---: | ---: | ---: | ---: |
| Assigned vaccine, earlier filter | 414 | 158 | 159 | 97 | 95 |
| Before 1990 | 76 | 4 | 71 | 1 | 0 |
| Assigned vaccine, stricter check | 166 | 55 | 57 | 54 | 54 |
| Before 1990 | 22 | 0 | 22 | 0 | 0 |
| Controlled infection with or without preceding vaccination, stricter check | 89 | 2 | 85 | 2 | 0 |

The earlier searches and link tracing recovered records beyond the vaccine queries. Without GEO and registry tracing the strategy would lose a route to all 54 supported vaccine papers without a direct PubMed hit. Other routes may still reach some papers. These observations cannot estimate how many reports all routes missed.

## Findings and response

| Topic | Finding | Response |
| --- | --- | --- |
| Concepts | Timing and study design are difficult to identify from titles. The vaccine queries alone missed most older retained records. | Keep assignment and repeated measurements as eligibility questions. Preserve supplementary routes in the [citation export](../catalog/publication-links.csv). |
| Boolean and proximity logic | Six grouping amendments gained 307 distinct keys. The one loss appeared in an unchanged query. An earlier proximity change gained 16 PMIDs. | Keep the [comparisons](search-validation.md) and their denominators distinct. Preserve the lost record in screening. The observed yield cannot validate phrase meaning. |
| Controlled indexing | The translated GEO search overlaps the vaccine search on 178 records. Heading expansion can retrieve a vaccination record through a broader query. | Retain translations and deduplicate by identifier. Evaluate indexing lag and alternative headings in a new, separately frozen strategy. |
| Free text | Removing all of pm6 changes discovery from 71 to 61 of the earlier 103 development items. That change removes more than the author names. | Avoid attributing all ten items to an author term. A matched comparison of author-free terms and multilingual variants remains a prospective question. |
| Syntax and fields | The two captures on 23 December and the one on 26 December reconciled for 46 strategies. Two spelling variants in pm8 translate alike. The benchmark ignored both vaccine queries. | Retain query translations. The corrected scorer counts both discovery purposes and refuses unknown query roles. A replay now includes all 314 vaccine-only PubMed hits. |
| Limits and exclusions | The date-limited pm5 and pm8 supplied the only direct PubMed hits for 53 earlier retained records. Five Europe PMC leads have animal indexing without a human heading. Four registrations depended on the control lookup ct11. | Preserve follow-up and control routes separately. Keep the [supplementary leads](../catalog/supplement-leads.md) outside the primary flow. A future removal of limits needs its own dated comparison. |

## Corrections to the benchmark

The two sets of 103 references have only 40 PMIDs in common. The [historical set](../catalog/historical-coverage.csv) includes one record with a PMC identifier only. The scorer now checks both sets, their known aliases, the four documented vaccine examples and the three original DOI probes. The team assembling a future panel must also declare other exposures and related families. Record the strategy digest with the panel before evaluation. Changes to databases, purposes, query IDs or exact terms require a fresh review. The scorer permits updated hit counts.

The [23 December publication links](../data/review/vaccine_links.csv) remain dated separately from the 26 December search. The live alias comparison uses the current 3,125-PMID frame. The earlier 2,631-PMID table remains available with the historical search only.
