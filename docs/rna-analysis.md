# POLIS | Combined transcriptomic data

**28 December 2026 · Analysis copy v1 · Based on RNA review 2026-12-28.2**

Start with **paired changes within study**. The analysis copy includes **3,175 profiles** across **407 local histories** in 11 cohorts from eight deposits. The 407 reference profiles support **2,768 follow-up comparisons**. The same person can contribute several comparisons. There is no verified count of distinct people across studies.

## Open a focused subset

Run `python start.py` inside the private analysis folder using the POLIS host environment. The pinned dependencies are in `requirements-host.txt` at the project root. The command checks the two focused files and prints counts by cohort. For an interactive session in that folder use the following.

```python
from start import load

blood = load("blood_12h")
pbmc = load("pbmc_day7")
print(blood.obs.groupby(["unit", "arm"], observed=True).size())
print(blood.shape, pbmc.shape)
```

Each subset has **one follow-up minus its own reference per history**. I chose these visits for technical comparability before examining any gene-specific changes. Treat them as exploratory examples. They are not biological endpoints from a registered protocol.

| View | Selection | What to retain in analysis |
| --- | --- | --- |
| `blood_12h.h5ad` | 28 whole-blood pairs across 9,956 genes at nominal hour 12. Duke DEE2 contributes 17 and the Oxford comparison group contributes 11. | Same subtype and visit, different studies, platforms and reference documentation. The Oxford prior-vaccine arm is separate. The denominator includes all technically eligible exposures regardless of clinical outcome. |
| `pbmc_day7.h5ad` | 172 day-7 seasonal vaccine PBMC pairs across 17,794 genes. Singapore contributes 155 single-batch histories. The two Atlanta phases contribute 11 and 6 controls without antibiotics. | Retain Singapore batch and the Atlanta phase. The phases share one trial. Age, recruitment, seasons and vaccines differ. No US or Singapore participant crosswalk was assumed. |

The two focused files use the intersection of genes measured in their participating studies. Each supplies the `reference`, `follow_up` and `assay_change` layers in source units. Their `X` matrices contain change in rank on their respective panels. Never concatenate ranks calculated on different gene sets. Filter the common `paired.h5ad` by `obs.panel` for the same pairs ranked on the universal 7,222-gene panel.

Use `load("blood_12h", population="clean")` to exclude a history with any warning. Use `population="schedule"` to restore flagged visits and histories with the required schedule, holding the same arm, time and batch rules fixed. These alternatives examine sensitivity to quality selection. A real biological difference can trigger a warning. The blood view has 18 entirely clean histories and 28 before QC. The PBMC view has 168 entirely clean and 176 before QC. See `panels.csv` for counts by cohort.

## Choose a matrix

- **`paired.h5ad`** contains 2,768 comparisons × 7,222 shared human Gene IDs. The primary matrix `X` measures **change in within-profile percentile points**. Positive values indicate movement up the ordering of the same genes. This is a relative measurement. It can miss a global shift. It is not a fold change. The layer `assay_change` retains the corresponding within-assay difference. Use it within its own cohort.
- **`profiles.h5ad`** contains the 3,175 selected reference and follow-up profiles on that same axis. For each sample the percentile is 100 × (average rank − 0.5) / 7,222, with ascending expression and average ranks for ties. No cohort is used to train another cohort's transformation. The rank metric reduces dependence on units while retaining platform and cell-composition differences.
- **`native.h5ad`** contains all 3,427 candidate profiles × 38,047 genes in the eight priority releases, including the 252 withheld rows. Values retain the original POLIS gene mapping and assay units. Filter to one cohort, then to its `varm["measured"]` column. Structural absences remain NaN. All 7,222 shared genes are observed in every candidate profile. Use Gene IDs as keys. Symbols are for display.

```python
import anndata as ad

a = ad.read_h5ad("paired.h5ad")
# One group's complete selected trajectories. Key repeated observations by history.
dee2 = a[a.obs.study == "P0001"].copy()
# Reproduce the pre-recovery row selection for sensitivity checks.
original = a[a.obs.frozen_selection].copy()
```

## Interpretation and exclusions

Use `sample_key` to look up a row in `samples.csv` or `pairs.csv`. A local `history` is scoped to the study and deposit. `reference_key` records the actual paired row. The reference is fixed before warning exclusions. Keep `unit`, `arm`, `family`, `nominal_hour` and `segment` in the design. Check `assignment_basis` before interpreting any arm label. `source_hour` preserves the source characteristics. For Oxford, the title and description identify nominal zero while the characteristics give only pre-challenge. The nominal gap remains blank there. DEE5 uses −30 hours, so its gap from reference differs from its study clock. Dose-boundary visits are not assumed to precede dosing. Actual sampling timestamps are unavailable.

- **Duke.** [Liu Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/) and [GEO](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) agree on the four cohorts, including separate protocols. Treat the groups as exposure cohorts. Subtype is not treatment assignment or proof of infection. DEE4 and DEE5 lack per-person intervention labels. Keep them outside untreated comparisons. The deposited arrays already include empirical Bayes adjustment. The [DREAM report](https://pmc.ncbi.nlm.nih.gov/articles/PMC6200745/) uses the name DEE4X and reports early treatment for some DEE5 participants. The [related clinical report](https://pmc.ncbi.nlm.nih.gov/articles/PMC4771939/) gives different timing. Neither is used to assign individual exposure times. Older releases and validation reports contribute no extra rows.
- **Oxford.** [Davenport](https://pmc.ncbi.nlm.nih.gov/articles/PMC4281383/) links the profiled cohort to [Lillie](https://pmc.ncbi.nlm.nih.gov/articles/PMC3369564/) and the [deposit](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE61754). Each group has 11 histories. Two submitted array columns are empty, one prior-vaccine sample at 12 hours and one comparison sample at 24 hours. Neither is part of the 12-hour comparison subset. Prior vaccination is taken from GEO. The parent study was nonrandomized. No linkage to the separate clinical table is required. The [correction](https://doi.org/10.1093/cid/ciz354) concerns clinical inference.
- **Imperial.** The [report](https://pmc.ncbi.nlm.nih.gov/articles/PMC13375583/) and [nasal deposit](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-13038) cover two registrations. The two source label prefixes are coded A and B for sensitivity analysis only. They do not identify a parent trial. Keep this combined nasal release separate. Within-assay differences use log₂(1 + size-factor-normalized counts). All other series use previously transformed levels without another logarithm.
- **Singapore.** [GSE107990](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE107990) describes a single vaccine cohort. The baseline treatment entry denotes timing. The [original](https://pmc.ncbi.nlm.nih.gov/articles/PMC6207627/) and [related](https://pmc.ncbi.nlm.nih.gov/articles/PMC8387917/) reports cite this deposit. Use the deposited normalization, which differs from the robust spline description in the first paper. The [registration](https://clinicaltrials.gov/study/NCT03266237) covers multiple age and frailty groups. The submitted regimen does not recover those strata. The file retains 11 batches. Six histories span batches and are outside the day-7 starter view. Missing batch fields elsewhere mean unreported.
- **VAX-010.** The [trial alias](https://clinicaltrials.gov/study/NCT01910519), [GPL13158 deposit](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE102012) and [paper's VAX-010 methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC8316438/) support an RMA array. The results section calls it sequencing. Use the deposited array and POLIS probe medians. The paper's highest-mean probe rule differs. Its separate seasonal cohort reuses Atlanta phase I. The [trial flow](https://clinicaltrials.gov/study/NCT01910519?tab=results) lists 35 starts with adjuvant and 15 without. The [ImmPort study](https://www.immport.org/shared/study/SDY1058), paper and deposited RNA labels agree on 34 and 16. We retain those labels, with 32 and 16 passing the longitudinal screen. Treat the groups as descriptive. The discrepancy does not identify a participant to relabel or justify a randomized treatment effect.
- **Chimeric vaccine.** The [paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC9741632/) and [GSE217770](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE217770) support three selected active regimens. The deposit's group codes must not be read as trial arm numbers. Preserve submitted day labels and log FPKM. All seven shifted visit suffixes in one history were reconciled using sample-linked processed files and verified numerically. These are the only additions. The [registry](https://clinicaltrials.gov/study/NCT03300050) and [interim trial report](https://pmc.ncbi.nlm.nih.gov/articles/PMC6928577/) give enrollment of 65. The [posted participant flow](https://clinicaltrials.gov/study/NCT03300050?tab=results) totals 66 starts, matching the deposit narrative. Group 4 has 16 starts in that table and 15 participants in the report. The sources do not establish a case-level explanation. The submitted matrix has 53 histories with seven visits each. Of these, 44 are in the active regimens and 43 pass the longitudinal screen. The trial-wide discrepancy remains separate from RNA eligibility.
- **Atlanta.** [Hagan](https://pmc.ncbi.nlm.nih.gov/articles/PMC6750738/) and [GSE120719](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE120719) support two recruitment phases in one study. The second recruited 11 additional volunteers. Eligibility differed. The [trial flow](https://clinicaltrials.gov/study/NCT02154061?tab=results) and the [ImmPort human groups](https://www.immport.org/shared/study/SDY1086) support 16 antibiotic and 17 comparison records. The registry lists one person enrolled but never vaccinated. The first deposit has one screening-only antibiotic record. The totals agree, without proof these are the same individual. Day zero in treated participants follows the start of antibiotics. This reference cannot estimate the full effect of antibiotic assignment.

## Analysis rules

For repeated visits, compare like arms and nominal times within each study, allowing for within-history dependence. Keep histories together in validation splits. Estimate compatible effects within cohorts before any synthesis. Account for study family, selection, batch and missing visits. Check heterogeneity before combining estimates and define a multiple-testing family before inference. Do not fit a single pooled model that treats profiles as independent or batch-correct across confounded specimens, studies and events. See [Cochrane guidance on individual participant data](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-26).

`structure.csv` reports the fraction of total squared variation associated with differences in cohort means. It uses all ranked genes, first at the reference and then in the paired changes. The Singapore analysis repeats this grouping by array batch. These are descriptive checks across different quantities, sensitive to sample size and the number of groups. They cannot distinguish cohort biology from processing or prove that batch effects vanished.

This derivative supports exploratory work. The technical review does not establish low risk of bias, complete source enrollment, raw laboratory quality or independent replication. Viral loads and clinical outcomes do not drive any selection or transformation.

## Audit trail

`cohorts.csv` records study-level evidence. `cohort-flow.csv` separates whole-trial enrollment, public sample sheets in scope, eligible histories and analyzed visits. The two Atlanta rows repeat the same trial totals. Blank enrollment fields indicate the absence of a unique registration for that row. `immport.csv` records human group totals verified from three published aggregate tables per study. The nonhuman reference group in SDY1086 is excluded. `evidence.csv` links 11 source extracts to deposits and sections. The paragraph numbers and checksums refer to the archived text extracts. `registrations.csv` records seven ClinicalTrials.gov records. Trial enrollment and allocation refer to whole protocols, never to the number or treatment of the profiled participants. `series.csv` accounts for all 19 original releases and distinguishes project analysis permission from the historical review fields. `visit-coverage.csv` separates observed, flagged and included visits. `source-map.csv` and `recovery-checks.csv` contain private technical identifiers. Keep the entire bundle local. The project records the user's confirmation of group analysis rights. No redistribution permission is inferred.

The selection fixes one reference per history and requires at least two unflagged follow-ups and an unflagged reference. It retains only those qualifying visits. Of 3,427 candidates, 252 are withheld. See `selection_reason` for the reason assigned to each row. A withheld visit can be unflagged. The historical `frozen_selection` field restores the prior profile set. Sorting by `history` and `nominal_hour` gives chronological order within a history.

The recovery checks use the deposited file links as the proposed assignment. For each processed count vector and each of two distinct undisputed columns, the program fits two global constants on alternating genes after cancelling gene-specific factors in a log ratio. It tests all 11,798 genes and requires exactly one of 371 columns to agree within 10⁻⁷. All old GSE217770 mapped values, flags and selections must be unchanged on recheck. `provenance.json` records input hashes and software. `python start.py --population clean` and `python start.py --population schedule` run the two sensitivity checks. `SHA256SUMS` covers the bundle. The separate dated archive and review remain unchanged.
