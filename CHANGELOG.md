# Release history

## 2026-12-23.1 · Unified POLIS IDs and assigned influenza vaccination

- [Protocol 1.1](docs/protocol.md) adds trials where influenza vaccination itself is the assigned challenge. The same people must contribute repeated host outcomes. Separate subsequent controlled infection and exclude natural experiments and observational vaccination. [Amendment, searches and examples](docs/vaccination.md).
- Migrated 95 catalog IDs to a single four-digit sequence without reusing the gap at P0009. Removed the source-based grouping, retained the [old ID lookup](data/review/legacy_ids.csv), and credited HR-VILAGE through the [original subset crosswalk](data/review/hr_vilage.csv). Earlier audit files preserve the identifiers they tested.
- Added P0097 through P0100 as preliminary vaccine-only records with [assignment and outcome locators](data/review/vaccine_evidence.csv). Three GEO listings join the worklist. Reopened the scope question for the ECLIPSE protocol and older vaccine groups. No reviewer decisions or file permissions are implied.
- Two captures agreed on the 46 strategies. The [change ledger](data/review/history/2026-12-22.2/to-2026-12-23.1.csv) records additions and query membership. Traced [linked publications](data/review/vaccine_links.csv) and flagged [214 earlier triage records](data/review/reassessment.csv). The [queue](catalog/screening.csv) now holds 3,969 distinct source keys, all pending.
- Defined [25 population labels](catalog/populations.md) for 107 claims and added a searchable population table to the offline catalog. Clarified [controlled access](data/README.md) and [review responsibilities](data/review/README.md). Added deterministic batch exports and a count of outstanding readings by stage.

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

Arrange independent search review, calibration and dual screening. Confirm cohort identity, eligibility, public reuse terms and visit maps before authorizing collation. See the [plan](docs/open-data-plan.md).

For subsequent entries, give the version, dates, protocol amendments and rationale, old and new retrieval totals, record changes, status of screening and adjudication, source or rights changes, affected products, reviewers and unresolved issues.
