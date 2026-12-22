# POLIS

**Pooled Omics of Longitudinal Immune Studies**

POLIS maps public evidence about human influenza challenge studies. It connects study reports, trial registrations and host-response datasets so a reader can check **which participants were measured, what was released and where two reports might describe the same people**.

**Public evidence map** · POLIS is preparing a living systematic review. This repository contains aggregate metadata and review tools. There is no pooled participant dataset.

<!-- review status -->
**Last search 2026-12-22 UTC · 95 preliminary catalog records · 0 formal record inclusions · 3,289 pending**

| Review step | Current evidence |
| --- | --- |
| Protocol registration | Prospective registration pending. Initial curation preceded the protocol. |
| Search validation | Known items checked. Independent validation and specialist review pending. |
| Independent screening | 0 decisions recorded for 3,289 queued records. |
| Full-text extraction | 96 of 96 population claims located. Independent checking pending. |
| Study and release appraisal | Linkage, bias and permission assessments pending. Current metadata unconfirmed for FR-FCM-Z2NZ. |
| AI use and accountability | ChatGPT/Codex and Claude assisted. Human roles and sign-off pending. |
<!-- end review status -->

[AI use and responsibilities](docs/ai-and-governance.md) · [Assessment of the work plan](docs/plan-review.md) · [Protocol v2 draft](docs/protocol-v2-draft.md)

[Browse the catalog](catalog/README.md) · [See the collation plan](docs/open-data-plan.md) · [Check review progress](catalog/review-progress.md) · [Read the protocol](docs/protocol.md)

## Start here

| If you want to… | Open |
| --- | --- |
| Find a study and follow the evidence | [Study index](catalog/study-index.csv) or [evidence by study ID](catalog/evidence.md) |
| See what is available and what still needs checking | [Release ledger](data/releases.csv), [priority worklist](catalog/collation.csv) and [coverage figure](catalog/figure-1.svg) |
| Understand the public Woods pilot | [Collation plan](docs/open-data-plan.md), [published protocols](data/review/dee_protocols.csv) and [aggregate checks](data/review/pilot.csv) |
| Trace links and unresolved eligibility questions | [Relationships](catalog/relationships.csv), [scope worklist](catalog/scope-triage.csv) and [record flow](catalog/selection-flow.svg) |
| Examine coverage and gaps | [Search validation](docs/search-validation.md), [reporting checklist](docs/search-reporting.md) and [supplementary probes](data/review/history/2026-12-22.2/supplement/run.json) |
| Audit the search and selection process | [Queries](data/review/queries.csv), [run log](data/review/run.json), [screening queue](catalog/screening.csv) and [decision ledger](data/review/decisions.csv) |
| Check what changed and what the tests missed | [Verification record](docs/verification.md), [fault tests](docs/fault-testing.md) and [reporting gaps](docs/reporting.md) |
| Use the catalog programmatically | [JSON](catalog/polis.json), [field definitions](docs/data-dictionary.md) and [checksums](catalog/SHA256SUMS) |
| Review a record or contribute a correction | [Contributor guide](CONTRIBUTING.md) and [change log](CHANGELOG.md) |

For interactive search, [download the project](https://github.com/nickbrazeau/POLIS/archive/refs/heads/main.zip), extract it and open [catalog/index.html](catalog/index.html) in a browser. It works offline, including filtering, study details and CSV export. Following a source link requires internet access.

## What the numbers mean

A catalog entry can represent a study family, a follow-up analysis or a lead that falls outside the first synthesis. **Documented** means public evidence supports the existence of a human influenza A study. It still needs an eligibility decision. The [current totals](catalog/README.md) count records, resources and search results separately.

**Open** includes current and previously reported public listings. Check the date and evidence level in the [access ledger](data/review/access.csv). Access conditions, permission to redistribute, participant linkage and eligibility are separate checks. The [public Woods pilot](data/review/pilot.csv) illustrates this distinction. The four influenza groups in [GSE73072](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) agree in aggregate with the [HR-VILAGE study metadata](https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M/blob/c68349578b97af04d1102eac5ad9f30f85362c53/study_meta.csv). Other respiratory groups share that accession. Counts alone cannot establish individual identity.

## Reproduce this checkout

The offline build and unit tests use Python 3.10 or newer with the standard library. The command below also requires Make. The [update guide](docs/update.md) gives the individual Python commands. No service credentials, server or data downloads are needed.

```sh
git clone https://github.com/nickbrazeau/POLIS.git
cd POLIS
make verify-edition
```

Run `python3 scripts/build.py` after editing the source tables. The [update guide](docs/update.md) explains live search reruns, independent verification and publication of a new edition. Historical results stay available through version control. Each edition identifies the reviewed search and the work still outstanding.

## Citation and reuse

Cite **POLIS contributors, POLIS influenza challenge catalog**, with the [version](CITATION.cff), commit and date used. Cite the source publications and data repositories for their own work.

[MIT](LICENSES/MIT.txt) covers original code. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) covers original review text and curated metadata. Source data retain their own terms. See the [license and attribution guidance](LICENSE.md).
