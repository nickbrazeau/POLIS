# Catalog data dictionary

[Catalog](../catalog/README.md) · [Methods](protocol.md) · [Rebuild and update](update.md)

The editable sources live under `data/`. The [schema](../data/schema.json) declares ordered columns, protocol version and scope. The decision ledger has a dedicated [reviewer schema](../scripts/screening.py). Amend the definitions and document a migration when changing fields. Files in `catalog/` are derived. CSV files use UTF-8, a header row and comma delimiters. Read accession numbers, PMIDs, query IDs, protocol identifiers and dates as text to preserve their spelling and precision. A blank field means unknown or inapplicable. A reported zero is meaningful. The year and its basis travel together.

## Keys and relationships

| File | Unit and primary key | Interpretation |
| --- | --- | --- |
| [Studies](../data/studies.csv) | Evidence record, `polis_id` | A persistent ID such as `P001`. It can refer to a study, study family, combined analysis or lead. Gaps are intentional. `year_basis` identifies the origin of the year. `scope_check` and `scope_sources` track remaining eligibility questions. |
| [Sources](../data/sources.csv) | Evidence reference, `source_id` | Short citation, source type and HTTPS URL. More than one URL can describe the same paper. |
| [Population claims](../data/counts.csv) | A population, definition, supporting source set and linked studies | `people` refers only to the specified population. One claim linked to multiple IDs is repeated in their detail views. Never add these views. |
| [Releases](../data/releases.csv) | Resource, `accession` | Contains repository, resource role, access route, modality, specimen, count and original unit. Use `selection_note` for subset or duplication warnings. |
| [Collation](../data/collation.csv) | One task per public primary listing, `accession` | Priority, stage, responsible role, rights review and acceptance criteria. [Joined worklist](../catalog/collation.csv) adds studies, repository, modalities, original count and URL. |
| [Overlaps](../data/overlaps.csv) | An evidence-backed relationship between multiple IDs | Returning participants, shared registrations, possible aliases and secondary reuse. A link need not imply a confirmed match. |
| [Access follow-up](../data/requests.csv) | A study group, measurement and access route | A published route or question. No application or approval is implied. |
| [HR-VILAGE](../data/hr_vilage.csv) | Backbone subset, `hr_id` | Crosswalk from POLIS ID to a source accession and selected study row. `subjects` and `observations` are study-specific. `observed_days` preserves the original decimal grid. |
| [Historical references](../data/historical.csv) | A citation, `source_id` | `carrat_reference` is a bibliography number. `hct_rows` are worksheet rows, which may describe arms or totals. `decision` is preliminary. |

The lists `study_ids`, `source_ids`, `scope_sources`, `review_sources`, `claim_ids`, `query_ids`, `subtype`, `modalities`, `specimens`, `characteristic_names`, `supplementary_files` and `hct_rows` use `|` as a separator. In the JSON build these fields become arrays. `observed_days` is a comma-separated list of numbers within a quoted CSV field and a numeric array in JSON. `observed_hours` is a pipe-delimited text value in both outputs. The pilot must preserve negative signs and fractional days. Empty scalar values become `null` and empty lists become `[]` in the catalog JSON. The audit ledger retains empty decision fields as blank text.

## Reading the categories

- **Backbone** denotes a selected HR-VILAGE subset. **External** covers the remaining evidence map, including studies with public Duke reports outside that selection. **Comparator** denotes non-influenza reference records.
- **Documented** requires public study evidence. **Candidate** needs further confirmation. **Combined** denotes pooled, follow-up or secondary reports. **Pipeline** indicates prospective or unreported work. **Watch** retains possible future scope decisions. **Excluded** and **Anchor** preserve out-of-scope examples or comparators. None of these values supplies an independent screening vote.
- **Dataset** marks a designated primary resource. **Companion**, **Derived**, **Mirror**, **Overlap**, **Index**, **Ancillary**, **Code** and **Hold** distinguish different relationships to original observations. The JSON field `definitions.roles` supplies the full definitions.
- **Open** denotes public files or a listing. **Managed**, **Registration**, **Request** and **Check terms** describe other access routes. A verified right to conduct one analysis never automatically confers redistribution rights.
- `priority` runs from 1 through 4. `Pilot`, `Queued` and `Hold` describe work status. `reuse_status` starts at `Review terms`. Every row has a `terms_url`, `terms_date`, `terms_level` (repository or specific deposit) and `terms_note`. The date identifies when the evidence was checked. A later `Verified` decision needs the precise permitted activity in `verified_use`. `Restricted` indicates constraints. The [collation plan](open-data-plan.md) describes the separate release requirements.

## Reading the evidence

- Each population claim has an immutable `claim_id`, a population, an observed or planned basis and a definition. `parent_claim` identifies a specifically supported subset. Only these links imply a numerical ordering. `registry_total` ties a whole-trial enrollment claim to a registration. Missing enrollment types in older registrations remain unknown.
- `trace_status` is Located when the stated value can be traced to a passage or public field identified by `locator_source` and `locator`. Pending means it remains to be checked. Unavailable means the checked route did not supply accessible evidence. `checked_on` records the source check. None of these implies independent verification. The new edition preserves baseline row order as C001 through C080 and appends C081 through C096.
- `scope_check` is a preliminary prompt. Wild-type wording identifies a publication source. Registry wording is limited to a registration. Neither represents a decision under the eligibility criteria.
- `overlap_id` identifies a question about participants, measurements, study identity, a registration or reanalysis. A shared registration requires a supporting overlap record with a locator. Related source citations and overlap flags do not transfer eligibility.
- A source may have multiple identifiers and copies. For example, the [Cohen article](https://doi.org/10.1097/00006842-199903000-00009) has a [publicly indexed text](https://www.academia.edu/93678956/Psychological_Stress_Cytokine_Production_and_Severity_of_Upper_Respiratory_Illness). The population locator names the same report. Its previous CiteSeerX link failed during the update.

## Review records

| Files | Fields and interpretation |
| --- | --- |
| [Edition](../data/review/snapshot.json) and [search run](../data/review/run.json) | Release and protocol versions, review date, fixed upstream revisions, search times, endpoint, purpose, returned counts and SHA-256 hashes. The query digest covers the compact UTF-8 JSON array `[database,query]`. Identifier digests cover sorted arrays of exact strings. |
| [Queries](../data/review/queries.csv) and [hits](../data/review/hits.csv) | One exact query per `query_id`. ClinicalTrials.gov queries are JSON parameter objects. One hit per `database,identifier` with all matching query IDs. `hits` on a query counts identifier matches for that query. |
| [Additional routes](../data/review/additional.csv) and [queue](../catalog/screening.csv) | Additional public evidence records are joined to sources. The queue combines searches, bibliography, releases and additional routes. `route` preserves multiple paths. An empty `query_ids` means the identifier came only from supplementary routes. DOI records matching structured DataCite results use that namespace. Other supplementary DOIs use `DOI`. |
| [Decisions](../data/review/decisions.csv) | One vote per database, identifier, stage and reviewer. `role` distinguishes reviewers from the adjudicator. `decision` and `reason` are controlled by the [protocol](protocol.md). Duplicate targets use two separate columns. `locator` records evidence location and rationale. `decided_on` uses YYYY-MM-DD. |
| [Study and analysis groups](../data/review/groups.csv) | `group_id` describes a study, arm or analysis within one catalog record. Claim IDs connect explicitly defined populations and a shared evidence source. This is a partial set of examples. Unlisted arms remain to be assessed. |
| [Registration links](../data/review/registrations.csv) | One evidence record and source pair. Only Linked entries populate the study index. Related, Separate and Conflict preserve contextual references without assigning a study. |
| [Correction ledger](../data/review/corrections.csv) | Target and field, referenced evidence, locator, action, reason and date. Queue and Hold retain unresolved leads. |
| [Full-text aliases](../data/review/report_aliases.csv) | Each linked PMC source has a PMCID and its known PMID or DOI. Several source links may describe the same report. |
| [Archive totals](../data/review/resource_totals.csv) | Dated source, locator, accession, count and unit for structured checks. GEO entries retain project, platform and publication date. A sample, experiment, file and participant are distinct units. |
| [Report checks](../data/review/report_checks.json) | Selected aggregate count claims, two-part reconciliation, the four published DEE groups and source locations for wording flags. These checks do not decide eligibility. |
| [PubMed notices](../data/review/notices.csv) | Cited PMID, notice type and linked PMID. Self denotes a publication type. Reciprocal links are preserved and numerical targets enter the queue once. Inspect the notice before altering an interpretation. |
| [Access evidence](../data/review/access.csv) | One row per resource. Listed access, count and unit are frozen separately. Evidence type distinguishes checks of metadata or reports from prior classifications. An affirmative analysis or redistribution decision requires the exact use, supporting source, named reviewer code and decision date. |
| [Metadata audit](../data/review/metadata_audit.json) | Public aggregate comparisons at the pinned revision. [Methods and limitations](metadata-audit.md) identify denominators, label definitions, missing data and repeated observations. |
| [Trials](../data/review/trials.csv) | `trial_id` is a ClinicalTrials.gov ID. Enrollment type distinguishes estimated and actual counts when available. `results_posted` is a registry flag. `decision` and `basis` are preliminary triage. |
| [Repository screen](../data/review/repository_screen.csv) | One initial classification per structured archive hit. `Catalogued` and `Alias` point to a retained resource. `Screened out` and `Unresolved` retain explanations. |
| [Citations](../data/review/bibliography.csv) and [related reports](../data/review/related_reports.csv) | Cited PMID, journal, publication date, DOI and PMCID where available. Display titles are shortened to at most 21 words. Use the original record for the full citation. The related-report table describes reuse or ancillary analyses. |
| [DEE protocols](../data/review/dee_protocols.csv) and [pilot](../data/review/pilot.csv) | Published study labels, Duke protocol IDs, reported years and denominators, with aggregate GEO counts and time grids. The ID identifies a protocol, never a person. |
| [GEO](../data/review/geo.csv) and [GEO field audit](../data/review/geo_fields.csv) | Full-series accession, platform, dates, related project, supplementary filenames and sample totals. Person/time labels and pairs are counts within recognized structured characteristics. `extra_pair_rows` counts records beyond one per distinct recognized pair. A blank field means the expected key was not detected. Other locations may carry relevant metadata. |
| [Other HR-VILAGE groups](../data/review/hr_mixed.csv) | Mixed-exposure rows with influenza-related descriptions and preliminary reasons for keeping them separate. |

## Amendment evidence

The [curation comparison](../data/review/history/2026-12-22.2/curation.csv) tracks keys and changed fields across ten earlier tables. The [verification record](verification.md) explains the ordinal migration for previously unkeyed rows. The [term observations](../data/review/history/2026-12-22.2/terms.csv) contain a source identifier, date, availability flags and pipe-delimited labels for matches in titles or summaries. The [term worklist](../data/review/history/2026-12-22.2/term-review.csv) uses POLIS ID, field and label as its key. Blank locations mean the tested fields yielded no corresponding term. These files are separate from reviewer assessments.

The same directory holds [version comparisons](../data/review/history/2026-12-22.2/versions.json), [Crossref notice relationships](../data/review/history/2026-12-22.2/updates.json) and a [landing-page log](../data/review/history/2026-12-22.2/links.csv). The URL digest covers the exact source string. HTTP status describes the first response for the requested URL without a fragment. See the [fault report](fault-testing.md) for the interpretation of the separate test logs.

## Local reviewer files

`materials.py` joins on the exact database and identifier, recording edition and public source URL. `title`, `summary`, `text_status` and `retrieved_utc` are local context. Augmented worksheets drop that context before staging a vote. The [practice](../scripts/calibration.py) file has a separate schema, `practice_only` mark and digest of the selected edition, seed and local material. The [field checks](../scripts/assessment.py) use a task key with the edition, record IDs, entity, field, question context and source hint. Read the [reviewer guide](../CONTRIBUTING.md) before preparing or comparing files.

## Generated products

The [relationship CSV](../catalog/relationships.csv) names both endpoint types and identifiers, the relationship, supporting sources and a locator or pointer to an editable table. A record may describe multiple studies or an analysis spanning several groups. The [scope worklist](../catalog/scope-triage.csv) gathers preliminary prompts and public listings by record. The [record flow](../catalog/selection-flow.svg) uses `review_status.stages`. Duplicate exclusions are already counted within their stage. A full-stage vote records the first documented attempt, including when a report is unavailable. The diagram does not deduplicate reports or estimate a number of studies.

[Study CSV](../catalog/study-index.csv) flattens one-to-many relationships as lists. [Evidence by ID](../catalog/evidence.md) includes population definitions and source links. [JSON](../catalog/polis.json) contains editable table values, definitions, the search manifest, screening progress and metrics. The [offline explorer](../catalog/index.html) embeds the same JSON. Browser exports represent the current filter and protect text that could be interpreted as a spreadsheet formula. Use the source tables for exact comparisons.

The [coverage graphic](../catalog/figure-1.svg) describes study and measurement combinations. Its symbols indicate access evidence, including reported or planned work. It omits records without a plotted modality and out-of-scope categories. A blank cell means no mapped evidence. The same accession can contribute to multiple rows. The terminal field `metrics.unique_people` remains null.
