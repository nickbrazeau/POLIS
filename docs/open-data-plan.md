# Collating public influenza host data

The first deliverable was **a reproducible manifest for the four influenza subsets of GSE73072**. A reviewer should be able to explain every retained or excluded record using public evidence, identify the permitted uses of the source, and reproduce the aggregate totals. The [host data companion](host-data-protocol.md) now builds a local matrix from 13 series. It preserves source scales and within-series labels. There is no cross-study participant census, comparable effect estimate or public redistribution of measurements.

[Prioritized worklist](../catalog/collation.csv) · [Full release ledger](../data/releases.csv) · [Study evidence](../catalog/evidence.md) · [Screening progress](../catalog/review-progress.md)

[Compare all 38 source listings](../catalog/host-inventory.csv) or open **Host data** in the [offline catalog](../catalog/index.html#files). The view includes original and supplementary sources, the primary open worklist and supported repository records. It shows which sources have no rows in either local file and why.

## Local expression file on 26 December

The [host matrix protocol](host-data-protocol.md) and [source comparison](../catalog/host-sources.md) report which parts of the first work order now have reproducible sample matches. The [per-series counts](../catalog/host-sources.csv) distinguish technical coverage from evidence supporting interpretation. The comparison keeps conflicting and unavailable sources visible. No restricted files, individual keys, expression values or contact details are distributed.

A [separate supplement](host-extension.md) checks nine further public vaccine deposits identified by the review. Six supply a second local file. Its [source links](../catalog/host-extension-links.csv) distinguish citations from identifiers and title leads. The [combined local collection](host-collection.md) aligns the two files by Gene ID and records their origin. Keep their study assessments distinct. Only the first file has a paired review at sample level.

## Decisions for this edition

- Use public Woods evidence from the [Duke study directory](https://medicine.duke.edu/divisions/infectious-diseases/research/institutes-and-labs/center-infectious-disease-diagnostics-1), [Liu et al., Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/#Tab1), trial registrations, publications and public repository records. Keep protocol numbers and publication names traceable to those sources.
- Start with host-response metadata. Keep controlled, registration-only and author-request resources in the evidence map. Do not assume access, contact custodians, or redistribute source files as part of this release.
- Treat a study, publication, participant, study episode, sample, assay, experiment and file as separate units. Resolve related publications and releases before any cumulative participant count. Use the [population claims](../data/counts.csv) and [overlap notes](../data/overlaps.csv).
- Run independent screening in parallel with metadata checks. No dataset advances into a synthesis on the strength of a catalog label or a matching sample count.

## Work order

Priorities describe dependencies. The roles below are proposed responsibilities, with no assigned individuals or deadlines. Each public primary listing has its own owner role, evidence link, status and acceptance check in the [worklist](../catalog/collation.csv).

| Order | Work and lead | Deliverable | Acceptance check |
| --- | --- | --- | --- |
| 0 | Review lead and two independent reviewers | Reviewed search strategy, calibrated decisions and a record-to-study crosswalk | Resolve disagreements and report missing evidence. Confirm the eligible human study arm, host outcome, repeated visits and exposure definition for every proposed import. |
| 1 | Data curator and rights reviewer | Public Woods pilot manifest for [GSE73072](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) | Reproduce the four subset totals below, log terms and document which representation is authoritative for each measurement. Keep ambiguous records out. |
| 2 | Data curator | Follow-up on two series with repeated measurements, [GSE90732](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE90732) and [GSE61754](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE61754) | Account for repeated measurements in the first series and establish an authoritative participant and arm map in the second. |
| 3 | Study reviewer | Nine listings including the three vaccine series | Document protocol, participant, tissue and visit evidence. Tabulate unresolved assignments and do not assume paired specimens. |
| 4 | Assay curator | Six complex single-cell, chromatin and cytometry listings | Identify the study subset and assay unit for each release. Resolve duplicate representations, umbrella projects and derived files. |
| Release | Independent verifier and maintainer | Versioned manifest, aggregate reconciliation, decision log and reproducibility report | A clean checkout reproduces the public products. An independent reviewer signs off on eligibility, provenance, rights and residual uncertainties. |

## First milestone in detail

The [pilot audit](../scripts/audit_pilot.py) reads public GEO characteristics and preserves aggregates only. It uses the virus and study label together, accepts the recorded spacing variation in DEE4, and checks group counts, distinct person–time pairs and every distinct relative time against the [pinned HR-VILAGE metadata](https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M/blob/c68349578b97af04d1102eac5ad9f30f85362c53/study_meta.csv). Published subset denominators provide a separate check in [Liu et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/#Tab1).

| Public group | POLIS record | Subject labels | GEO records | Distinct times |
| --- | --- | --- | --- | --- |
| DEE2 | [P0001](../catalog/evidence.md#P0001) | 17 | 355 | 21 |
| DEE3 | [P0002](../catalog/evidence.md#P0002) | 24 | 477 | 20 |
| DEE4 | [P0003](../catalog/evidence.md#P0003) | 19 | 386 | 21 |
| DEE5 | [P0004](../catalog/evidence.md#P0004) | 21 | 482 | 23 |

**The aggregate check passes.** Of 2,886 records in the full respiratory series, 1,700 are in these four groups and 1,186 are outside the influenza selection. The four groups sum to 81 study-specific subject labels. This check cannot establish that each record corresponds to the same person and visit across releases. See the [observed time grids](../data/review/pilot.csv) and [full-series field audit](../data/review/geo_fields.csv).

**The pilot remains open.** The next decisions are to confirm the intended use, check source-specific redistribution rights, document review of the eligible study arms, and reconcile identifiers using published crosswalks. HR-VILAGE is a harmonized representation of the source experiments. Count each measurement once. Retain GSE17156, GSE30550 and GSE52428 as overlap checks. The [published Woods comparison](https://pubmed.ncbi.nlm.nih.gov/23326326/) and [HR-VILAGE duplicate notes](https://github.com/XuejunSun98/HR-VILAGE-3K3M/blob/c8d0eb9616f2ad60f30c9882928798a9cd209130/README.md) disagree about an H1N1 subset. The [extended metadata audit](metadata-audit.md) found 647 one-to-one file name matches to DEE2 and DEE3. Keep two unmatched baseline entries unresolved.

The [Grzesiak wearable analysis](https://pubmed.ncbi.nlm.nih.gov/34586364/), [Schott genetics report](https://pubmed.ncbi.nlm.nih.gov/36465279/) and [Sigma Plus registration](https://clinicaltrials.gov/study/NCT04204993) remain published evidence leads. No additional Woods participant counts are implied by the four-group pilot.

See the [six-subset comparison and external field checks](metadata-audit.md) for candidate coverage, repetitions and disagreements. The [access ledger](../data/review/access.csv) covers all release roles. The [request register](../data/requests.csv) records the reason, responsible role and next step. No requests have been sent.

### What the terms links establish

The [worklist](../catalog/collation.csv) distinguishes a policy covering a repository from an explicit license on a deposit. In the 23 December edition, 17 listings point to the relevant policies from [GEO](https://www.ncbi.nlm.nih.gov/geo/info/disclaimer.html), [NCBI](https://www.ncbi.nlm.nih.gov/home/about/policies/), [EMBL-EBI](https://www.ebi.ac.uk/about/terms-of-use/) and [FlowRepository](https://flowrepository.org/terms_of_service). The [versioned Zenodo deposit](https://zenodo.org/records/17654451) lists CC BY 4.0. All 18 still require review against the proposed use. No rights over the underlying studies are granted by this worklist.

## What must be resolved next

| Study family | Concrete problem | Decision before aggregation |
| --- | --- | --- |
| [ITS](../catalog/evidence.md#P0006) | 108 GEO rows occupy 105 distinct subject–time pairs. | Explain the three additional rows. Keep the original measurements distinct. Record which cohorts contributed to model development and independent validation. |
| [Oxford](../catalog/evidence.md#P0005) | The 88 records have four structured time labels. The sample titles supply 22 distinct codes with four matches each to the pinned subset. | Verify assignment and vaccination group against a source key. |
| [NIH](../catalog/evidence.md#P0014) | GSE118223 spans repeat study episodes. GSE253685 and GSE253686 have different date grids and a registry discrepancy. | Resolve the protocol and repeated-participation evidence, reconcile four missing blood group labels and retain separate tissue-specific visits. |
| [FLU010](../catalog/evidence.md#P0013) | The 145 randomized, 118 entering the challenge period and 114 bulk contributors are different populations. GSE299820 has 755 records with no structured person or visit field recognized by the audit. | Verify the [Dryad companion](https://doi.org/10.5061/dryad.rr4xgxdgt) against a documented visit key. Check the three child BioProjects and GSE306525 for overlapping subsets. |
| [BioVacSafe](../catalog/evidence.md#P0011) and [Imperial](../catalog/evidence.md#P0012) | In GSE175551 the patient number restarts in each infection group, so seven numbers cover 12 sample codes. The report's paired analysis also has 12 people. E-MTAB-13038 spans two registrations. | Confirm the 12 codes against the report. Resolve cell fractions and study assignment. Keep managed blood data separate from the nasal release. |
| [Vaccine trials](vaccination.md) | The three additional GEO listings include partial assay coverage, staggered visits and counts that refer to different stages. | Check source assignment and separability, reconcile the 140 listed and 136 analyzed samples for P0097, and document the basis for each repeated participant group. |
| [Cytometry](../catalog/evidence.md#P0018) and [FluPRINT](../catalog/evidence.md#P0025) | Published profiles, repository files and derived matrices have different units. | Verify file coverage and parent trial identity. Assess the childhood vaccine and adult validation groups separately. Avoid counting a version and concept DOI twice. |

## Manifest and release rules

1. **Record the release.** Preserve accession, version, source URL, date checked, original unit, expected scope, linked study and report IDs. For each authorized file record its repository name, byte length, checksum algorithm and digest, and the transformation version. Where rights are uncertain publish only permissible metadata and source links.
2. **Record the rights decision.** Cite the terms URL, date, use being assessed, reviewer and permission scope separately for access, analysis and redistribution. The [GEO disclaimer](https://www.ncbi.nlm.nih.gov/geo/info/disclaimer.html) and the [HR-VILAGE card](https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M) are starting points. Check individual source and consent conditions. The [POLIS license](../LICENSE.md) applies to original contributions.
3. **Keep original identifiers scoped to the source.** When authorized, maintain a separate nonpublic mapping across study, arm, episode, local participant, specimen, visit, assay and replicate. Preserve original time value, unit, reference event and derived relative day. Keep fractional times, later visits, explicitly missing values and repeat measurements. Do not infer identity from demographics, visit schedules, labels alone or row order.
4. **Reconcile by unit.** For each source and subset require that retained, excluded and unresolved rows sum to the source total. Report duplicate representations separately. Flag missing times, extra pairs, unmatched visits and inconsistent arms. Avoid replacing missing values or collapsing replicates during initial collation.
5. **Publish the audit trail.** Release the versioned aggregate counts, inclusion and exclusion reasons, source links, transformations, tests and known gaps. Keep any material with unresolved rights outside the public checkout. Defer pooled estimates and outcome models until a separate analysis protocol addresses cohort overlap, missingness, assay comparability and validation leakage.

The [update guide](update.md) gives the commands for reproducibility checks. The [review protocol](protocol.md) defines the eligibility and adjudication rules.
