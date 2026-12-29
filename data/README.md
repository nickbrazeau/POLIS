# The POLIS data tables

Start with the [index of POLIS IDs](../catalog/record-index.csv). [studies.csv](studies.csv) describes the 99 initial records with more extensive manual links. [The expanded index](../catalog/review-findings.md#what-does-an-identifier-mean) also includes new report groups and single records. Each `polis_id` identifies one evidence record. All sources share a single sequence, for example `P0001`, `P0015` and `P0100`. IDs do not rank the evidence or guarantee unique cohorts. A paper can report several arms. A later paper can reuse the same people.

The tables here describe the evidence. The [review folder](review/README.md) shows how POLIS found and checked it. The [catalog](../catalog/README.md) is generated from these tables. No participant files, private dashboards, credentials or individual assay values are included.

| Question | Start here | Follow the link |
| --- | --- | --- |
| What was studied? | [Studies](studies.csv) | Use `pathway` to separate infection challenge, assigned vaccination, sequential exposure, mixed or uncertain arms and context. Read the evidence note and the [protocol](../docs/protocol.md). |
| Which people does a count describe? | [Population claims](counts.csv) | Join `population` to [populations.csv](populations.csv). Read the [worked examples](../catalog/populations.md). |
| Where did that claim come from? | [Sources](sources.csv) | Match `source_ids` to `source_id`. Check the locator and source date in the relevant claim. |
| Who wrote a report? | [Study references](../catalog/study-references.csv) | Match the source key or publication ID. The `authors` field preserves order and separates names with a vertical bar. [Attribution notes](../docs/verification.md#publication-authors) explain group credits and missing bylines. |
| What can be accessed? | [Releases](releases.csv) | Match `accession` to the [dated access review](review/access.csv). Keep `records` with `unit`. Sample, file and person counts differ. |
| Is the same evidence being counted twice? | [Overlap questions](overlaps.csv) | Check [registration roles](review/registrations.csv), [groups](review/groups.csv) and the [relationship index](../catalog/relationships.csv). |
| What remains to be done? | [Collation](collation.csv) and [access follow-up](requests.csv) | One work item per public primary listing. Requests describe possible routes. No request or approval is implied. |
| Where are older studies recorded? | [Historical references](historical.csv) | Follow bibliography and workbook references into the same review process. |

## Read a population claim

Each row of [counts.csv](counts.csv) states how many people a **specific source** describes for a group, stage or analysis. Start with the row’s `definition`. The [glossary](../catalog/populations.md) gives the common meaning and counting cautions for every label.

- **Recruited** records whom authors describe as recruited. **Enrolled** uses the reported study or arm enrollment. Verify `basis` before interpreting a target as an observed count.
- **Assigned** includes nonrandom allocation. **Randomized** requires random allocation. **Vaccinated** and **Challenged** record receipt of different exposures. Neither proves complete follow-up.
- **Analyzed** applies to the named analysis. **Profiled** applies to the stated assay or extract. **Paired measurements** requires evidence of the same outcome in the same people at two visits. **Repeated** flags return across separate study episodes.

A `claim_id` such as `C033` identifies one claim. A `parent_claim` records a supported subset. Empty means no nesting has been asserted. A person can be counted in several analyses. Never sum rows to obtain a unique population. [P0015](../catalog/evidence.md#P0015) shows 74 enrolled, 71 challenged and 65 analyzed. Those are three descriptions of study flow.

## What “Managed” means

`role` describes what the resource is. `access` describes how files can be obtained. A **managed dataset** has `role=Dataset` and `access=Managed`. A public catalog entry points to controlled files. Approval for a defined use must come from the custodian or access committee. See the [EGA access process](https://www.ega-archive.org/access/request-data/how-to-request-data/) and [NIH dbGaP access guidance](https://grants.nih.gov/policy-and-compliance/policy-topics/sharing-policies/accessing-data/dbgap).

| Access value | Interpretation |
| --- | --- |
| Open | Public files or a public listing have been reported. Verify the date, availability and permitted use. |
| Managed | Access to the underlying files requires authorization. The listing itself can be public. |
| Registration | The documented route requires registration and acceptance of terms. |
| Request | Contact the identified custodian through the published request route. |
| Check terms | The access route or applicable terms still need verification. |

A managed index can point to a managed dataset. It adds no new participant group. Check `analysis` and `redistribution` separately in [access.csv](review/access.csv). `Undetermined` records the lack of a verified decision. POLIS’s own licenses do not govern third-party files.

## Join and update

Use `|` to split multi-value cells such as `study_ids` before joining. A source claim linked to several IDs remains one claim. Read [the field dictionary](../docs/data-dictionary.md), [ordered column schema](schema.json) and [update guide](../docs/update.md) before editing. Rebuild the derived products using `python3 scripts/build.py` at the repository root.
