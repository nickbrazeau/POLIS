# POLIS · Independent RNA review

**Edition 2026-12-28.4 · 28 December 2026, New York**  
[11 primary decisions](../data/review/history/2026-12-28.4/rna-adjudication/adjudication.csv) · [39 analysis rules](../data/review/history/2026-12-28.4/rna-adjudication/actions.csv) · [59 populations](../data/review/history/2026-12-28.4/rna-adjudication/denominators.csv) · [Evidence](../data/review/history/2026-12-28.4/rna-adjudication/evidence.csv) · [Citation record](../data/review/history/2026-12-28.4/rna-adjudication/screen.csv)

**Use the current RNA selection for descriptive, within-cohort longitudinal analyses.** The independent review retained all **3,175 selected profiles, 407 study-specific histories and 2,768 paired changes** across 11 cohorts. It added no individual assignments. The paired view covers 7,222 shared genes. Histories can overlap across cohorts. Analyze comparable cohorts separately, account for repeated observations and keep related study families together.

| Cohort | Selected histories | Paired changes | Decision for analysis |
| --- | ---: | ---: | --- |
| Duke DEE4 | 19 | 330 | Count DEE4 and DEE4X once. Leave individual treatment and time missing. |
| Duke DEE5 | 21 | 424 | Keep one mixed cohort. The published 14/7 split cannot assign individuals. |
| Imperial | 17 | 95 | Keep one nasal stratum. Use deposited 0 as the baseline code. The actual interval to each later visit is unknown. |
| VAX-010 | 48 | 316 | Use the deposited vaccine groups descriptively. No randomized or received-treatment contrasts. |
| CVIA 057 | 43 | 252 | Use the deposited active regimens. Keep clinical flow and RNA eligibility separate. |

**Sensitivity analysis.** Omitting both Duke cohorts, Imperial and VAX-010 leaves **1,603 paired changes from 302 histories** in seven cohorts and five study families. Both focused panels retain their original 28 and 172 pairs. This exclusion changes the mix of studies and specimens. It does not establish exchangeability or randomization elsewhere.

## What the reviewers decided

Two AI reviewers used separate contexts and locked first judgments before seeing the previous dispositions. They agreed on **11 of 11** questions. A separate source adjudicator upheld six supported findings, one resolved enrollment discrepancy, three unavailable individual assignments and one conflict over VAX-010 allocation. The [32 subsidiary findings](../data/review/history/2026-12-28.4/rna-adjudication/issues.csv) preserve conflicting statements even when one source is strong enough to guide analysis. [Actions](../data/review/history/2026-12-28.4/rna-adjudication/actions.csv) include seven additional cross-checks and say which evidence would change each decision. The final rules take precedence when a later check narrows a reviewer’s conclusion. A rule to withhold a field closes the review decision while leaving the fact unknown.

Two further AI reviewers screened 94 citations in different orders. They agreed on 91. A separate adjudicator evaluated all three disagreements and 20 other records. The methods reviewer independently reconstructed source membership, numerical changes and the five analysis views. These reviewers shared a model and source material. This targeted review has **no independent human sign-off**. It did not repeat the entire discovery search, regrade risk of bias or reprocess raw reads.

### Duke

[Liu Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/), [DREAM](https://pmc.ncbi.nlm.nih.gov/articles/PMC6200745/) and [a GSE73072 reanalysis](https://pmc.ncbi.nlm.nih.gov/articles/PMC10317018/) support DEE4 and DEE4X as names for one H1N1 cohort. A [secondary figure](https://pmc.ncbi.nlm.nih.gov/articles/PMC12644894/#Fig1) calls an RSV series DEE4. The primary roster assigns RSV to DEE1. The [DREAM dictionary](https://www.synapse.org/Synapse:syn5647810/wiki/399110) limits the individual early-treatment variable to DEE5. The DEE4 cohort's 0% early treatment cannot establish individual receipt.

[An explicit DEE5 cohort description](https://pmc.ncbi.nlm.nih.gov/articles/PMC6298190/) cites both Liu and [McClain](https://pmc.ncbi.nlm.nih.gov/articles/PMC4771939/). McClain reports 14 early and seven standard recipients. The DREAM development split of 13 and eight serves a different purpose. The roster and study table place seven sham volunteers in the rhinovirus study, despite a stray sentence in the dictionary. Retain 21 in DEE5.

Prefer the clinical report's **36 hours** when describing the trial. DREAM says 24 hours. Neither supplies a verified administration time per RNA history. The treatment markings in McClain Fig 1D have no documented shared numbering scheme with GEO. The [training file](https://www.synapse.org/Synapse:syn6043449) and [held-out data](https://www.synapse.org/Synapse:syn6613428) were unavailable for anonymous inspection. A verified key must cover both partitions. Do not match by row number, ordering, sampling time or outcome.

### Imperial

The [pooled report](https://www.nature.com/articles/s41591-026-04483-7) names both parent trials and describes 30 participants with 27 analyzed. Its Methods list 21 nasal and 19 blood contributors sent for sequencing. The three participant exclusions and the later removal of three nasal and one blood sample are distinct stages. [E-MTAB-13038](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-13038) and [ENA](https://www.ebi.ac.uk/ena/browser/view/PRJEB62868) agree on 238 paired-file rows, 119 profiles and 18 histories. The [companion figure workbook](https://pmc-oa-opendata.s3.amazonaws.com/PMC11608262.1/41467_2024_54764_MOESM6_ESM.xlsx) reproduces all 119 nasal history–visit combinations. The [companion paper](https://www.nature.com/articles/s41467-024-54764-3) says 17 nasal participants. There are 17 deposited baselines and 17 selected histories. The authors do not explain their denominator. These counts alone cannot identify the paper's subgroup.

The [sensor study](https://pmc.ncbi.nlm.nih.gov/articles/PMC9384446/) has a one-digit discrepancy between the abstract and Methods. Its ethics reference and [trial protocol](https://cdn.clinicaltrials.gov/large-docs/93/NCT04204993/Prot_SAP_000.pdf#page=1) support NCT04204993. This is a report-level match. The companion paper cites one ethics reference while the pooled study identifies two. [Blood in E-MTAB-13041](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-13041) has no exact individual–day matches to the blood identifiers in the figure sheet. No parent key follows from matching labels across tissues. The trials' H3N2 starts of [10](https://clinicaltrials.gov/study/NCT02755948?tab=results) and [20](https://clinicaltrials.gov/study/NCT04204993?tab=results) are upper bounds if histories represent distinct participants. Withhold trial-specific estimates until an authoritative key covers the entire nasal release.

**The baseline date is unknown for all 95 nasal changes.** Extended Data Fig 1d–e in the pooled report and the companion Methods describe day −14. The [first protocol](https://cdn.clinicaltrials.gov/large-docs/48/NCT02755948/Prot_SAP_000.pdf#page=11) marks screening and day −14, but section 1.10.1 also describes about a week. In the [second protocol](https://cdn.clinicaltrials.gov/large-docs/93/NCT04204993/Prot_SAP_000.pdf#page=13), Table 1 marks screening and section 1.11.1 describes days −7 and −3. None establishes the visit used as the reference for each history.

The initial adjudication resolved the meaning of the **label**. A further protocol review ruled out assigning a common **interval**. Keep baseline-relative differences by nominal follow-up day. Do not use the stored `reference_hour` or `nominal_gap_h` as elapsed time for Imperial. The figure sheet uses a swab label, while both Methods and the deposit specify nasal curettage. Retain the nasal scrape designation.

### VAX-010

**Enrollment is 50.** The [registry](https://clinicaltrials.gov/study/NCT01910519?tab=results) records 99 screened, 50 enrolled and 46 completing. Two participants withdrew and two stopped because of adverse events. With AS03 listed first, the registry and [Williams thesis](https://etd.library.emory.edu/downloads/8623hz37b?locale=it#page=12) give **35/15**. [Two trial reports](https://pmc.ncbi.nlm.nih.gov/articles/PMC8316438/) use [34/16 for randomized groups](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158788/), which matches the labels in [GEO](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE102012) and [ImmPort](https://www.immport.org/shared/study/SDY1058). No reviewed source explains the split.

Second-dose accounts also differ. Williams reports 33/15, [Ellebedy Fig 1A](https://pmc.ncbi.nlm.nih.gov/articles/PMC7395544/) describes 33/17 and a [companion article](https://pmc.ncbi.nlm.nih.gov/articles/PMC7888560/) describes 34 adjuvanted adults receiving both doses. Keep all three attributions. Trial completion, sample availability and dosing are separate questions.

- All 384 GEO extraction records identify **whole blood**. This agrees with S11 of the [secondary supplement](https://pmc-oa-opendata.s3.amazonaws.com/PMC13611591.1/vaccines-14-00792-s001.zip). S5 calls the material PBMC. Use whole blood.
- The [secondary paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC13611591/) associates 49 people with 384 arrays. Fifty histories have samples in the first period, 49 have a day-0 sample, 48 have a day-21 sample and 47 have both. The authors' intended meaning of 49 remains unclear. The six [before-filtering pair counts](../data/review/history/2026-12-28.4/rna-adjudication/vax-visits.csv) match S5 using the reference for each period. Repeated rows in the workbook are not independent populations.
- The 48 histories retained locally include 46 with later coverage and **45 with a selected day-21 reference**. Each of days 22, 24 and 28 has 43 selected samples, 42 of which have that reference. This supports 126 potential second-period pairs. The frozen matrix still compares all 129 later visits to **day 0**.

### CVIA 057

The [interim trial report](https://pmc.ncbi.nlm.nih.gov/articles/PMC6928577/#f0002), [final report](https://doi.org/10.1038/s41591-020-1118-7) and [registry](https://clinicaltrials.gov/study/NCT03300050?tab=results) explain the extra allocation. One ineligible participant was randomized in error and replaced before treatment. Count 66 initially allocated and 65 after exclusion. The RNA Methods and GEO description imply receipt by all 66. The primary trial flow takes precedence for the 61 treated. Do not subtract a second person on the basis of the registry's noncompletion categories.

| Population | G1 | G2 | G3 | G4 | G5 | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial allocations and baseline | 20 | 15 | 5 | 16 | 10 | 66 |
| Reported after exclusion | 20 | 15 | 5 | 15 | 10 | 65 |
| Any treatment | 19 | 14 | 3 | 15 | 10 | 61 |
| All scheduled treatments | 16 | 13 | 2 | 15 | 10 | 56 |
| Completed study | 17 | 13 | 2 | 15 | 9 | 56 |
| Deposited RNA | 16 | 13 | 0 | 15 | 9 | 53 |
| Active RNA candidates | 16 | 13 | 0 | 15 | 0 | 44 |
| Selected RNA | 15 | 13 | 0 | 15 | 0 | 43 |

The two 56-person populations differ. The [RNA report](https://pmc.ncbi.nlm.nih.gov/articles/PMC9741632/) explicitly omitted G3 as equivalent to G5. Removing G3 from either milestone leaves 54, with different distributions. The [release](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE217770) has 53 histories and 371 profiles. No individual reason for the difference was established. A [pooled serum study](https://pmc.ncbi.nlm.nih.gov/articles/PMC10622865/) also counts 44 contributors, including ten placebo recipients. Its population differs from the 44 active RNA candidates. A [secondary report](https://pmc.ncbi.nlm.nih.gov/articles/PMC8828479/#Fig4) describes 17 donors in a caption narrower than its [source workbook](https://pmc-oa-opendata.s3.amazonaws.com/PMC8828479.1/41586_2021_4356_MOESM7_ESM.xlsx). Use its broader either-visit category only for that assay.

The interim and final figures report **74 and 131 assessed**. The protocol and statistical analysis plan provide no numerical reconciliation. Do not compute a single screening rate. The RNA report also mixes day 1 and day 0 conventions and uses both 92 and 93 for one later visit. Keep the seven GEO labels without shifting them.

**A shared day-0 label does not establish a common elapsed interval.** [Protocol Table 14](https://cdn.clinicaltrials.gov/large-docs/50/NCT03300050/Prot_000.pdf#page=104) and sections 6.1.3.1 and 6.1.4.1 place the first RNA reference at Visit 02 on the preceding day for G1–G3 and at Visit 03 on the first vaccination day for G4–G5. Later visits have permitted windows. Use the protocol visit as design metadata only. Actual dates were unavailable.

A later review set aside this series because the sample mapping was unclear. Current file links cover all 371 profiles. Of the filename suffixes, 301 match directly, 63 differ by zero padding and seven have an offset within one history. The [numerical replay](../data/review/history/2026-12-28.4/rna-adjudication/replay.json) verifies the seven using 14 comparisons against 371 candidate columns across 11,798 shared features. The current mapping is supported. Earlier archive availability remains unknown.

## Using the companion

From the delivered review directory, with the original RNA analysis folder alongside it, use the existing POLIS environment and disable bytecode writes in the read-only directory.

```python
import review

pairs = review.load("paired")
sensitivity = review.load("paired", omit_open=True)
nasal = pairs.obs.query("study == 'P0012'")
print(nasal.groupby("review_imperial_followup_day", observed=True).size())
```

The reader checks hashes and sample keys before attaching fields. It accepts `paired`, `profiles`, `native`, `blood_12h` and `pbmc_day7`. Pass a Boolean for `omit_open`. The original metadata and matrices remain available. In the adjudicated reader, missing flags mean the field does not apply.

| Fields added to the observations | Use |
| --- | --- |
| `review_open_assignment`, `review_limit` | Identify the four cohorts with restricted assignments and the specific restriction. |
| `review_imperial_visit_role`, `review_imperial_followup_day`, `review_imperial_gap_verified` | Distinguish the reference from a positive follow-up day. The last flag is false for all 95 pairs. No elapsed time has been inferred. |
| `review_has_selected_day21`, `review_has_selected_after_day21` | Distinguish VAX-010 reference availability and subsequent coverage in selected histories. |
| `review_day21_pair_available` | Identifies which selected post-day-21 visits also have a selected day 21. It does not recalculate a change. |
| `review_cvia_group_number` | Source group of the deposited regimen. Local G01, G02 and G03 correspond to published groups 4, 2 and 1, respectively. |
| `review_cvia_planned_baseline_visit` | Protocol reference for the deposited regimen. This is the planned visit and does not establish the actual collection day. |
| `review_timing_note` | Study-specific timing limits. |

## Review trail

[Protocol](../data/review/history/2026-12-28.4/rna-adjudication/protocol.json) · [Review receipt](../data/review/history/2026-12-28.4/rna-adjudication/review.json) · [Source ballot A](../data/review/history/2026-12-28.4/rna-adjudication/sources-a.csv) · [Source ballot B](../data/review/history/2026-12-28.4/rna-adjudication/sources-b.csv) · [Screen A](../data/review/history/2026-12-28.4/rna-adjudication/screen-a.csv) · [Screen B](../data/review/history/2026-12-28.4/rna-adjudication/screen-b.csv) · [Screen adjudicator](../data/review/history/2026-12-28.4/rna-adjudication/screen-adjudicator.csv) · [Notice checks](../data/review/history/2026-12-28.4/rna-adjudication/index-links.csv)

The four focused searches returned 95 hits for 94 unique records. The separate 19-paper anchor check added five unique identifiers. The reviewers retained 37 candidates between them. The prior evidence supplied one additional record. We also checked the remaining exclusions for mentions in article bodies, tables and appendices. The final [screen](../data/review/history/2026-12-28.4/rna-adjudication/screen.csv) records 43 targeted passage checks, 41 article text searches, one preprint PDF, one public preview, one indexed publisher excerpt, one abstract-only record and six verified version links. Ten dispositions changed. No additional cohort was counted.

The full CVIA publisher PDF was unavailable. We checked [the public preview](https://www.academia.edu/47284386/A_chimeric_hemagglutinin_based_universal_influenza_virus_vaccine_approach_induces_broad_and_long_lasting_immunity_in_a_randomized_placebo_controlled_phase_I_trial) against the interim figure, abstract and registry. Williams was available through indexed excerpts. [PMID 42263551](https://pubmed.ncbi.nlm.nih.gov/42263551/) remained abstract-only. No custodian has been contacted.

[Methods audit at intake](../data/review/history/2026-12-28.4/rna-adjudication/methods-aggregate.json) · [Population reconstruction](../data/review/history/2026-12-28.4/rna-adjudication/methods-counts.json) · [Matrix checks](../data/review/history/2026-12-28.4/rna-adjudication/methods-matrix.json) · [Monitored evidence](../data/review/history/2026-12-28.4/rna-adjudication/watch.json)

The methods files preserve the first audit, including weaknesses it identified in the previous implementation. The current code rejects invalid filter types and impossible trial splits. The current monitor also checks changes to authorship, version, access and correction metadata. The screening capture and the expanded 68-source verification capture have separate receipts. A clean replay verifies those snapshots. Any new evidence requires a dated review before changing an assignment.
