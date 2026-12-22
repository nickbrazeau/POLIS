# Search reporting record and specialist review

**22 December 2026 · Internal preparation for a public evidence map**

The [search results and methods](search-validation.md) separate production searches, supplementary feasibility work and a prospective independent test. This record follows the [PRISMA-S items](https://pmc.ncbi.nlm.nih.gov/articles/PMC7839230/). The completed retrospective searches have had no independent specialist review. A later review cannot be presented as prospective peer review of those searches.

## PRISMA-S coverage

| Item | Evidence and gaps |
| --- | --- |
| 1. Databases and interfaces | [Protocol](protocol.md#discovery-and-reproducibility), [endpoints](../data/review/run.json) and [exact terms](../data/review/queries.csv). PubMed, GEO DataSets and BioProject use NCBI E-utilities. Archive interfaces are BioStudies ArrayExpress, PRIDE and DataCite. |
| 2. Multiple indexes on one platform | Requests ran separately even on shared hosts. Additional Europe PMC and OpenAlex searches are [feasibility probes](search-validation.md), outside the primary ledger. |
| 3. Trial registries | The structured search covers ClinicalTrials.gov API v2. Other records came from [individual sources](../data/review/registrations.csv). A separate EU register search and a Crossref search for ISRCTN records were tested. Direct ISRCTN and CTIS landing pages did not supply a verifiable full search count in the initial check. No claim of complete WHO ICTRP, CTIS, ISRCTN or ANZCTR coverage. |
| 4. Other online resources | [Public source directory](../data/sources.csv), [supplementary leads](../data/review/additional.csv) and [historical crosswalk](../data/historical.csv). The first edition’s browsing pathway and all rejected leads cannot be reconstructed. Woods sources were public. |
| 5. Citation tracing | [Cited and citing records](../data/review/history/2026-12-22.2/supplement/occurrences.csv) from Europe PMC for two reviews. Expand to all eligible reports after formal review. Check unseen citations, data statements, cross-links, corrections and newer versions. Net eligible yield is pending. |
| 6. Correspondence | No outreach during this amendment. The [request log](../data/requests.csv) contains follow-up questions and responsible roles. Recover any earlier contacts from the responsible contributors before reporting them. |
| 7. Other identification | [Releases](../data/releases.csv), [bibliography](../data/review/bibliography.csv), [notices](../data/review/notices.csv), clinical registration cross-links and the published HR-VILAGE metadata. Report supplementary routes once per identifier. |
| 8. Exact strategies | Primary [query table](../data/review/queries.csv), [original strategy](../data/review/history/2026-12-22.1/queries.csv), [pilot](../data/review/history/2026-12-22-pilot/queries.csv) and dated [probe requests](../data/review/history/2026-12-22.2/supplement/run.json). Retrieve parameters and pagination from the [primary](../scripts/recheck_searches.py) and [supplementary](../scripts/supplement.py) implementations. |
| 9. Restrictions | No language filter. English terms may miss non-English material. Some PubMed searches exclude animal-only indexing. pm5 ends in 2007 and pm8 in 2008. Archive organism, source, series, project, author and date restrictions are query-specific. Ranked probes had explicit cutoffs. |
| 10. Methodological filters | No validated methodological filter is identified in the retained record. Inspect the custom animal-only exclusion and nonhuman indexing errors. Do not label local syntax as a validated sensitivity filter. |
| 11. Reuse of earlier strategies | Prior reviews supplied leads and historical comparisons. The record does not establish reuse of a complete published strategy. Cite any borrowed clauses and adaptations in future revisions. |
| 12. Updating | [Versioning and rerun procedure](update.md), [membership changes](../data/review/history/2026-12-22.1/to-2026-12-22.2.csv) and [second capture](../data/review/history/2026-12-22.2/replication.json). All checks to date are same-day comparisons. No long-term maintenance history is available. |
| 13. Dates | UTC start and finish are retained by strategy in the [primary](../data/review/run.json) and [supplementary](../data/review/history/2026-12-22.2/supplement/run.json) captures. The public status uses the primary search date. |
| 14. Peer review | Independent review pending. The checks below are internal observations. Obtain and answer a specialist assessment before running a new definitive search. |
| 15. Source totals | [Search and queue counts](../catalog/review-progress.md) include 4,384 query matches, 3,208 database keys and 81 additional identifiers. [Supplementary yields](search-validation.md) remain separate. Counts of unique eligible reports require adjudication. |
| 16. Duplicate handling | [Code](../scripts/screening.py) combines exact database identifiers, preserving routes. [Alias checks](../scripts/audit_identifiers.py) flag possible overlaps. A duplicate exclusion needs a retained record. Report versions, different reports of a cohort and reused measurements require separate manual decisions. |

## Brief for independent peer review

Use the [PRESS guideline](https://pubmed.ncbi.nlm.nih.gov/27005575/) with the next proposed strategy. The following internal notes support a review. They provide no specialist signature. Record each recommendation, response, changed query ID, evidence for retaining or changing the clause, date and result of an independent recheck. Retain signed material under appropriate permissions. Publish only consented attribution.

| Topic | Question for the information specialist | Current evidence and proposed action |
| --- | --- | --- |
| Question and concepts | Do historical and modern descriptions, volunteer populations and longitudinal evidence all have a path into screening? | A required assay or download term could suppress eligible work. Evaluate the discovery route independently of molecular availability. |
| Boolean and proximity logic | Do the six edited clauses reflect the intended meaning? Is unordered adjacency appropriate? | Review [grouping changes](../data/review/history/2026-12-22.1/strategy-to-2026-12-22.2.csv), [phrase warnings](../data/review/history/2026-12-22-pilot/phrase-warnings.json) and platform translations. Retain old IDs and inspect all losses. |
| Controlled indexing | Which controlled headings supplement title and abstract searches across time? | Check vocabulary changes, organism indexing, missing terms and indexing lag. Compare pre-indexed and later indexed versions. |
| Free text | Which spelling variants, synonyms, study names and languages alter coverage? | Test historical phrases and a version without named authors. Keep author-dependent routes visible. The three recent DOI checks are tuning examples. |
| Syntax and fields | Are field tags, phrases, date windows and endpoint restrictions translated correctly? | Check PubMed translations, query parameters, archive indexing and [pagination tests](../tests/test_retrieval.py). A successful HTTP response cannot establish conceptual validity. |
| Limits and exclusions | Does each restriction survive a test against lost or uniquely retrieved references? | Examine animal-only exclusions, date cutoffs, incomplete registries and publication delay. Record any trial of a second index and unindexed sources separately. |

Before adopting an additional source, agree its unit, scope, language coverage, costs, terms and rerun method. Priority gaps include an independently searched second bibliographic database, broader trial registries, multilingual strategies, direct archive searches and citation links for eligible reports. The limited [probes](search-validation.md) do not replace this work. For each route report matched keys, candidate duplicate reports, newly included reports and study families after dual review. A high yield from tracing should trigger a review of missed search concepts. The proposed 5% warning is a discussion threshold and needs an explicit denominator.
