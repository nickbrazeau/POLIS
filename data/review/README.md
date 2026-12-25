# How POLIS reviews the evidence

This folder is the **audit trail** for the public [study catalog](../studies.csv). It connects searches, citations, registrations and deposits to the claims in [data](../README.md). It also records the questions still open. The folder contains public metadata and aggregate checks. Reviewer worksheets, downloaded article text and participant data are kept out of the repository.

## Does someone read every record?

No. [Protocol 1.2](../../docs/protocol.md#independent-screening) concentrates human review on [13 reports](../../catalog/shortlist.md). The first nine concern controlled infection. The last four concern trial-assigned vaccination alone. The [AI readings](../../docs/ai-screening.md) helped choose the reports. A record that was set aside still appears in the full queue with its existing review status. Sensitivity is unknown.

### A practical way to share the work

1. Give two independent people the same 13 records on separate [private worksheets](../../CONTRIBUTING.md#screen-a-frozen-edition). The files contain no other votes, AI responses, track names or selection notes. Records keep the public reading order.
2. Read the full evidence independently. Both AI readers advanced these reports, so nobody screens the titles first. Resolve any disagreement through a distinct third reviewer.
3. Count one reading per record, stage and person. The team has at most 50 readings. These reports take 26, and disagreements can add up to 13. Record any work outside the current ledger in `other_reads`, including re-readings.
4. Stage decisions privately, check evidence and reviewer independence, then update the [decision ledger](decisions.csv) after review. The [live workload](../../catalog/review-progress.md#what-needs-a-human-reading) separately shows what it would take to review the entire queue.
5. Trace linked reports, registrations and releases before counting studies. One decision applies only to its database and identifier. The [prioritization table](shortlist.csv) allows a new lead to lack a POLIS ID until its relationship is verified. A reserve entry receives no worksheet.

## What screening.csv does

[screening.csv](../../catalog/screening.csv) is a **generated status report**, one row per database and identifier. Rebuild it with [the build script](../../scripts/build.py) after a validated change to the inputs. Do not enter votes there. The [decision ledger](decisions.csv) holds the individual reviewer and adjudicator decisions. A header-only ledger means the independent review has yet to begin.

| Column | How to read it |
| --- | --- |
| `database` and `identifier` | Together these make the unique record key. Multiple queries that find the same key share one row. Other databases can use other identifiers for the same evidence. |
| `url` | A starting link to check the source. A URL does not prove access to the underlying files. |
| `route` | All ways this record entered the queue, such as a search, cited literature, a GEO citation or a release. |
| `query_ids` | Matches in [queries.csv](queries.csv). A blank cell indicates supplementary identification only. |
| `stage` | `screen` for a first look at the title and summary, or `full` for the full evidence. Listed reports start at `full`. |
| `status` | `unreviewed`, `one_review` or `conflict` describe work in progress. Resolved initial advancement switches the row to `full`. Resolved outcomes can be `include` or `exclude`. `unavailable` and `unclear` remain pending. |
| `reason` | One ordered protocol reason for a resolved exclusion. |
| `duplicate_database` and `duplicate_identifier` | The retained record when the reason is `duplicate`. No cycles or chains. |

For example, [GSE52005](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE52005) was found by `geo1`, `geo2` and `vg1`. All three lead to one screening row. The [linked report](https://pubmed.ncbi.nlm.nih.gov/24495909/) has its own row. Their evidence is cross-referenced under [P0097](../../catalog/evidence.md#P0097). Neither the link nor an initial catalog entry supplies a reviewer decision.

The [23 December alias check](history/2026-12-23.1/pubmed-aliases.csv) compared the public DOIs and PMCIDs attached to every PubMed record in this queue. No alias pointed to two PMIDs. Some records have no alternate identifier. The check cannot tell whether different papers include the same participants.

## What else is in the folder?

| Purpose | Inputs and checks |
| --- | --- |
| Reconstruct a search | [Edition and source revisions](snapshot.json), [queries](queries.csv), [run and digests](run.json), [hits](hits.csv), [additional routes](additional.csv) and [past editions](history/2026-12-22.2/run.json). |
| Find relevant evidence | [Cited literature](bibliography.csv), [PMID, DOI and PMCID lookup](history/2026-12-23.1/pubmed-aliases.csv), [related publications](related_reports.csv), [full-text aliases](report_aliases.csv) and [publication notices](notices.csv). |
| Check the reading order | [Sample fields and counts](sample_sheets.csv), [report choices](shortlist.csv), [unlinked challenge leads](challenge_leads.csv) and [second reading totals](history/2026-12-25.1/focus.json). |
| Inspect decisions | [Registry triage](trials.csv) and [repository triage](repository_screen.csv) contain provisional curator notes. A row marked `Screened out` remains in the queue and can be reconsidered. [Reviewer decisions](decisions.csv) are the only source of formal votes. |
| Revisit vaccine evidence | [Previous exclusions](reassessment.csv), [registry and GEO publication links](vaccine_links.csv), [assigned vaccine evidence](vaccine_evidence.csv) and the [amendment methods](../../docs/vaccination.md). |
| Check identity and denominators | [Former POLIS IDs](legacy_ids.csv), [registrations](registrations.csv), [groups](groups.csv), [report checks](report_checks.json) and [corrections](corrections.csv). |
| Verify public data descriptions | [GEO series](geo.csv), [field coverage](geo_fields.csv), [resource totals](resource_totals.csv), [metadata audit](metadata_audit.json) and [access evidence](access.csv). |
| Trace source credit | [HR-VILAGE source labels](hr_vilage.csv), [mixed series](hr_mixed.csv), [public Duke protocol links](dee_protocols.csv) and [aggregate pilot checks](pilot.csv). |

[Field dictionary](../../docs/data-dictionary.md) · [Review progress](../../catalog/review-progress.md) · [Search maintenance](../../docs/update.md)
