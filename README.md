# POLIS

**Pooled Omics of Longitudinal Immune Studies**

POLIS maps public evidence on longitudinal human responses to controlled influenza infection and trial-assigned influenza vaccination. It connects study reports, trial registrations and host-response datasets so a reader can check **which participants were measured, what was released and where two reports might describe the same people**.

**Public evidence map** · The long-term aim is a living systematic review. This edition is not one. People will read 13 of its 3,969 records, so its study counts are not review results. This repository contains aggregate metadata and review tools. There is no pooled participant dataset.

**[Start with the challenge studies](catalog/shortlist.md)** · [Download the reading list](catalog/shortlist.csv) · [Open the offline catalog](catalog/index.html)

The list holds 13 reports. Nine concern controlled infection, and four concern vaccination that a trial assigned. Start with the Duke, ITS and Oxford reports. Eleven of the 13 have a public sample sheet with repeated visits under the same label. Nobody has confirmed that each label is one person. The other two still need a confirmed key to people and visits. Check the source and limitations beside each report before drawing conclusions.

<!-- review status -->
**Last search 2026-12-23 UTC · 99 preliminary catalog records · 0 formal record inclusions · 3,969 pending**

| Review step | Current evidence |
| --- | --- |
| Protocol registration | Prospective registration pending. Initial curation preceded the protocol. |
| Search validation | Known items checked. Independent validation and specialist review pending. |
| Independent screening | 0 decisions recorded for 3,969 queued records. The AI readings set aside 1,965 records. No person has checked them, and none is excluded. 9 controlled infection reports come first, then 4 assigned vaccine reports. AI helped set priorities. Sensitivity is unknown. |
| Full-text extraction | 107 of 107 population claims located. Independent checking pending. |
| Study and release appraisal | Linkage, bias and permission assessments pending. Current metadata unconfirmed for FR-FCM-Z2NZ. |
| AI use and accountability | ChatGPT/Codex and Claude assisted. Human roles and sign-off pending. |
<!-- end review status -->

[AI use and responsibilities](docs/ai-and-governance.md) · [Assessment of the work plan](docs/plan-review.md) · [Protocol v2 draft](docs/protocol-v2-draft.md) · [AI screening and priorities](docs/ai-screening.md)

[Browse all POLIS IDs](catalog/README.md#study-index) · [See the collation plan](docs/open-data-plan.md) · [Check review progress](catalog/review-progress.md) · [Read the protocol](docs/protocol.md)

## Which studies qualify?

[Protocol 1.2](docs/protocol.md) covers controlled seasonal influenza A infection and trials where the study assigns influenza vaccination. Vaccination can be the only challenge. The same participants must have repeated host measurements. Check that the vaccine group has at least one post-vaccination observation. Separate later controlled infection from vaccination. Exclude observational vaccination, natural experiments and studies relying only on natural exposure. [Examples, searches and limitations](docs/vaccination.md) explain the amendment.

## Start here

| If you want to… | Open |
| --- | --- |
| Find a study and follow the evidence | [Study index](catalog/study-index.csv) or [evidence by study ID](catalog/evidence.md) |
| See what is available and what still needs checking | [Release ledger](data/releases.csv), [priority worklist](catalog/collation.csv) and [coverage figure](catalog/figure-1.svg) |
| Understand which participants were counted | [Population definitions and examples](catalog/populations.md), [claims](data/counts.csv) and [machine-readable glossary](data/populations.csv) |
| Learn what the review folder contains | [Data guide](data/README.md) and [review audit trail](data/review/README.md) |
| Prepare independent reviews | [Private worksheets and offline forms](CONTRIBUTING.md#screen-a-frozen-edition) and [how votes are counted](data/review/README.md) |
| Understand the public Woods pilot | [Collation plan](docs/open-data-plan.md), [published protocols](data/review/dee_protocols.csv) and [aggregate checks](data/review/pilot.csv) |
| Trace links and unresolved eligibility questions | [Relationships](catalog/relationships.csv), [scope worklist](catalog/scope-triage.csv) and [record flow](catalog/selection-flow.svg) |
| Examine coverage and gaps | [Search validation](docs/search-validation.md), [reporting checklist](docs/search-reporting.md) and [supplementary probes](data/review/history/2026-12-22.2/supplement/run.json) |
| Audit the search and selection process | [Queries](data/review/queries.csv), [run log](data/review/run.json), [screening queue](catalog/screening.csv) and [decision ledger](data/review/decisions.csv) |
| Check what changed and what the tests missed | [Verification record](docs/verification.md), [fault tests](docs/fault-testing.md) and [reporting gaps](docs/reporting.md) |
| Use the catalog programmatically | [JSON](catalog/polis.json), [field definitions](docs/data-dictionary.md) and [checksums](catalog/SHA256SUMS) |
| Review a record or contribute a correction | [Contributor guide](CONTRIBUTING.md) and [change log](CHANGELOG.md) |

For interactive search, download the ZIP of the branch or commit you are reading, extract it and open [catalog/index.html](catalog/index.html) in a browser. It works offline, including filtering, study details and CSV export. Following a source link requires internet access.

## What the numbers mean

Each catalog record uses a single POLIS ID such as `P0001`. The [migration table](data/review/legacy_ids.csv) connects older links. [Sun and colleagues](https://doi.org/10.1038/s41597-026-08752-5) contributed the HR-VILAGE metadata used to cross-check six study subsets. The [source crosswalk](data/review/hr_vilage.csv) connects their labels to the POLIS IDs. A catalog entry can represent a study family, a follow-up analysis or a lead that falls outside the first synthesis. **Documented** means public evidence supports the existence of a human influenza challenge or assigned vaccination study. It still needs an eligibility decision. The [current totals](catalog/README.md) count records, resources and search results separately.

**Managed** means the underlying files require controlled access. A public description can be visible before any authorization. Files, indexes and ancillary resources have separate roles. See [access definitions](data/README.md) and check permissions for analysis and redistribution.

**Screening** uses [AI readings](docs/ai-screening.md) to prioritize a small number of reports. Two people read the full evidence for each listed report independently, and a third settles any disagreement. The 13 reports take 26 readings and at most 39, within a team limit of 50. [Review progress](catalog/review-progress.md) shows what has been read, and the [role list](docs/ai-and-governance.md) shows who is still needed. The [full queue](catalog/screening.csv) preserves all other leads. Only [reviewer votes](data/review/decisions.csv) change formal status. This targeted approach can miss eligible studies.

**Open** includes current and previously reported public listings. Check the date and evidence level in the [access ledger](data/review/access.csv). Access conditions, permission to redistribute, participant linkage and eligibility are separate checks. The [public Woods pilot](data/review/pilot.csv) illustrates this distinction. The four influenza groups in [GSE73072](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) agree in aggregate with the [HR-VILAGE study metadata](https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M/blob/c68349578b97af04d1102eac5ad9f30f85362c53/study_meta.csv). Other respiratory groups share that accession. Counts alone cannot establish individual identity.

## Reproduce this checkout

The offline build and unit tests use Python 3.10 or newer with the standard library. The command below also requires Make. The [update guide](docs/update.md) gives the individual Python commands. No service credentials, server or data downloads are needed.

```sh
git clone https://github.com/nickbrazeau/POLIS.git
cd POLIS
# For the proposed edition in pull request 8, fetch the review branch.
git fetch origin refs/pull/8/head
git switch --detach FETCH_HEAD
make verify-edition
```

Run `python3 scripts/build.py` after editing the source tables. The [update guide](docs/update.md) explains live search reruns, independent verification and publication of a new edition. Historical results stay available through version control. Each edition identifies the reviewed search and the work still outstanding.

## Citation and reuse

Cite **POLIS contributors, POLIS influenza challenge and vaccination catalog**, with the [version](CITATION.cff), commit and date used. Cite the source publications and data repositories for their own work.

[MIT](LICENSES/MIT.txt) covers original code. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) covers original review text and curated metadata. Source data retain their own terms. See the [license and attribution guidance](LICENSE.md).
