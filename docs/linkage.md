# Linking viral measurements to host RNA

**27 December 2026 · Edition 2026-12-27.7** · [Search the evidence](../catalog/linkage.html) · [All POLIS IDs](../catalog/linkage-records.csv) · [All resources](../catalog/linkage-series.csv) · [Counts](../catalog/linkage-summary.json) · [Controlled sources](../catalog/viral-load.md)

In the [combined collection](host-collection.md), 972 RNA samples link to participants with a verified clinical series. [Walters](#walters-2025) links by study day and [Duke](#duke-dee2) by schedule, with matching reported hours for nine pairs. A separate vaccination cohort has later shedding measurements linked to baseline RNA. **No RNA and clinical specimen pair has a verified common collection time.** Individual values and identifier maps stay private.

| Source | What is linked | What the timing allows |
| --- | --- | --- |
| [Walters, P0016](#walters-2025) | 74 people, 617 RNA observations and 296 clinical entries | 550 same-day matches, including 541 strict. The other 67 RNA samples link to the participant only |
| [Duke DEE2, P0001](../catalog/evidence.md#P0001) · [GSE73072](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) | 17 people, 355 blood RNA observations and 170 nasal wash results | 118 scheduled follow-up pairs, 34 reference-day pairs, 203 additional RNA samples linked to the person only |
| [The Gambia, P0552](https://pubmed.ncbi.nlm.nih.gov/35028607/) · [GSE159884](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE159884) | 82 baseline nasal RNA samples, 164 later visits and 492 component results | One pre-vaccination expression time, shedding on days 2 and 7. Outside the combined file |
| Remaining combined collection | 4,569 RNA rows with no verified quantitative series, including 2,207 controlled-group and 2,362 vaccination rows | Missing evidence does not establish a negative result or absence of testing |

The cohorts differ in exposures, tissue combinations, timing and outcome scales. Keep their denominators separate. A verified file linkage does not establish eligibility or permission for analysis.

## Walters 2025

**Same participant and study day confirmed.** [Walters et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/#F3) report a mixed vaccinated and unvaccinated cohort. The [BioStudies package](https://www.ebi.ac.uk/biostudies/literature/studies/S-EPMC12375958) supplies the missing individual tables. [S1](https://ftp.ebi.ac.uk/pub/databases/biostudies/S-EPMC/958/S-EPMC12375958/Files/NIHMS2097372-supplement-Supplemental_data_file_1.xlsx) is the primary clinical source. [S16](https://ftp.ebi.ac.uk/pub/databases/biostudies/S-EPMC/958/S-EPMC12375958/Files/NIHMS2097372-supplement-Supplemental_data_file_16.xlsx) checks a subset.

### How a visit was established

- In S1, `Sheet1` rows 3–76 contain 74 distinct study codes, 37 per group. Columns D and H identify the study code and group. AD through AG record nasomucosal qPCR on Phase 2 days −1, 1, 3 and 7. The adjacent respiratory panel, symptoms and serology are different measurements.
- The [linker](../scripts/walters_visits.py) starts from retained expression columns. It requires exact agreement on study-local code, group and study day after checking the tissue, Phase 2 title, submitted date field, GEO sample, source map and host index. It respects the distinct group dictionaries of the two series. No prior exclusion was reversed. Of 636 GEO submissions, 617 were in the checked host file.
- For S16 the 60 unique sample names on the Figure 3 clinical sheet must also name expression columns and match retained nasal titles, including suffixes. All 15 participants have all four days. Every entry agrees with S1 for group, zero status and numeric value within 10⁻⁸ on the stored scale. S16 supplies no additional observations. The check uses the tabulated day labels and values, independent of the heatmap order.
- The source reader preserves the original stored decimal text. A separate read with openpyxl 3.1.5 and an independent reconstruction from the host observation index, GEO labels and workbooks agreed on all matches. Neither check validates the original measurement itself.

| RNA series | Submitted | Retained | Participants | Same-day RNA | Distinct participant-days | Strict RNA |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [PBMC](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE253685) | 339 | 333 | 69 | 266 | 264 | 257 |
| [Nasal epithelium](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE253686) | 297 | 284 | 71 | 284 | 284 | 284 |
| Combined, counting subjects and visits once | 636 | 617 | 74 | 550 | 296 | 541 |

Sixty-six participants contributed both tissues. Two repeated PBMC person-days account for four RNA records. Keep both records flagged per visit. The 67 day-5 PBMC records have no corresponding S1 column and receive no clinical value. The original [strict RNA rule](host-collection.md) requires a reference visit, two or more other visits and no repeated visit in the series for that person and tissue. It applies to the whole RNA trajectory before clinical matching. It removes nine matched RNA rows and retains a qualifying RNA draw for every clinical visit.

| Study day | Both tissues, strict | PBMC only, strict | Nasal only, strict | Clinical visits | Strict RNA samples |
| --- | ---: | ---: | ---: | ---: | ---: |
| −1 | 64 | 3 | 7 | 74 | 138 |
| 1 | 59 | 3 | 12 | 74 | 133 |
| 3 | 60 | 3 | 11 | 74 | 134 |
| 7 | 62 | 3 | 9 | 74 | 136 |
| Total | 245 | 12 | 39 | 296 | 541 |

**Count once per clinical key.** The [day table](../catalog/walters-days.csv) counts RNA draws separately. Fifty-four participants have strict draws in both tissues at every measured day. The complete-case subset may differ from the full cohort. Neither completeness nor day alignment establishes freedom from selection bias.

### Walters qPCR scale and zeros

**Use the published GAPDH-normalized 40 − ΔCt scale. Preserve all 168 zeros with their reason marked unknown.** The [methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/#S16) and [Figure S6 caption, page 8](https://ftp.ebi.ac.uk/pub/databases/biostudies/S-EPMC/958/S-EPMC12375958/Files/NIHMS2097372-supplement-Supplemental_Methods_and_Figures.pdf#page=8) agree on the formula. The earlier [source index](../data/review/history/2026-12-27.5/visits/support.csv) incorrectly called this Figure S3. The [corrected index](../data/review/history/2026-12-27.6/measurement/sources.csv) identifies the same PDF by checksum.

- **Scale.** S1 abbreviates the heading to `40-Ct`. Two entries exceed 40 and both recur in S16. A literal 40 minus a nonnegative raw Ct cannot produce them. The normalized interpretation is consistent with the data. The paired raw Ct components are unavailable for independent recalculation. [Figure 3A](https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/figure/F3/) labels its axis log₂. Preserve the reported values without taking a further log or converting to copies per volume.
- **Coding.** S1 stores 296 numeric constants, including 168 zeros displayed as dashes. The other 128 entries are all above 20. The gap suggests a special code but establishes no reporting threshold. S16 repeats 31 zeros among its 60 entries. The paper’s explicit zero rule applies to protein measurements only. Twelve qPCR zeros coincide with a positive [nasal wash respiratory panel](https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/figure/F1/). The two tests cannot substitute for each other.
- **Denominator.** The [study design](https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/#S12) lists 148 qRT-PCR samples alongside nasal wash testing. [Figure S1, page 3](https://ftp.ebi.ac.uk/pub/databases/biostudies/S-EPMC/958/S-EPMC12375958/Files/NIHMS2097372-supplement-Supplemental_Methods_and_Figures.pdf#page=3) shows nasal RNA collection on four days. S1 includes 16 nonzero values on day −1 and 14 on day 7. Assigning all tests to days 1 and 3 solely because 74 × 2 = 148 would leave those 30 entries unexplained. The count of 296 scheduled entries does not establish how many tests were performed.

**The figures do not supply a universal rule for zeros.**

| Source | Evidence | Inference limit |
| --- | --- | --- |
| Figure S6 | Both panels show day 1 points at zero. The caption gives 69 participants. S1 has 60 nonzero day 1 entries. | If the figure uses 69 distinct S1 participants, at least nine contribute a zero. The figure does not explain why. |
| Figure 3A | The day 3 median for the one-day shedding group is above zero. S1 contains 14 zeros among the 19 participants in this group. | Keeping every zero would give a median of zero, even after removing any five participants. A caption total of 69 alone cannot explain that median. The day-specific inclusion rules are unknown. |

The [workbook check](../scripts/walters_measurement.py) also compares the two printed Figure S6 statistics at their displayed precision. It uses day 1 `AE` with baseline `BP` (mean nasal SIgA, squared Pearson correlation) and `AZ` (serum HAI, squared Spearman correlation with average ranks for ties). Neither all 74 entries nor the 60 nonzeros reproduce either label. These are checks of two simple interpretations. No participant subset was fitted to the figures.

**Use in POLIS.** Count scheduled visits once, including those with unresolved zero codes. Keep the original decimal in `as_reported`. For zeros, `status` is `zero_unresolved` and `nonzero_value` stays blank. This flag conveys no distinction among nondetection, an unreported low value, an invalid test, an untested visit or an actual result of zero. Keep the [aggregate evidence](../data/review/history/2026-12-27.6/measurement/audit.json) separate from analysis eligibility. Neither substitution nor automatic complete-case exclusion is justified. Resolving these codes requires the authors’ data dictionary, test-status flags and figure inclusion rules.

### Registration and scope

The paper cites [NCT01971255](https://clinicaltrials.gov/study/NCT01971255), which ran in 2013–2015. [NCT03845231](https://clinicaltrials.gov/study/NCT03845231) and its [protocol](https://cdn.clinicaltrials.gov/large-docs/31/NCT03845231/Prot_SAP_000.pdf#page=1) fit the 2019 timing and protocol 19-I-0058. Registry enrollment of 82 is a different denominator. The candidate registration remains provisional and neither registration supplied a participant key. The [J013 bias judgment](../catalog/risk-of-bias.html#J013) applies to the mixed-group serum protein outcome. It does not grade this linkage or a new RNA analysis.

## FLU010

**Assay metadata reconciled. No verified clinical join.** [Thistlethwaite et al.](https://pubmed.ncbi.nlm.nih.gov/40966076/) report a principal single-cell comparison among placebo recipients. Vaccinated comparators and the two-arm [parent trial](https://clinicaltrials.gov/study/NCT03883113) have separate denominators. PCR area under the curve measures cumulative burden over a period. No amount at either RNA visit follows from that summary.

| Source | What the audit verified | Limit |
| --- | --- | --- |
| [GSE299820](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE299820) and [PRJNA1276569](https://www.ebi.ac.uk/ena/browser/view/PRJNA1276569) | The 755 count columns each match a GEO record, BioSample, experiment and run. There are 299 placebo and 456 vaccine submissions. | One bulk release. No subject and visit translation. The [supplement](https://ars.els-cdn.com/content/image/1-s2.0-S2211124725010836-mmc1.pdf#page=10) totals 699 after quality checks. |
| [Single-cell RNA](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA1273890) | 44 records, 25 placebo and 19 vaccine. Among 22 distinct `isolate` labels, ten placebo and seven vaccine labels have exactly one record on each of days −1 and 28. Three labels occur at one visit and two have a repeated day. | Archive labels provide candidate pairs. The ten placebo labels agree numerically with Figure 1. This does not establish which records entered it. Tables S1 and S2 list 21 placebo and 11 vaccine samples. |
| [Accessibility](https://www.ebi.ac.uk/ena/browser/view/PRJNA1276501) | 37 of 39 sample aliases also occur in single-cell RNA, agreeing on arm, day and isolate field. | This overlap is between assays. No bulk column exactly equals a single-cell sample alias. Different labels cannot rule out shared participants. |

The [metadata check](../scripts/flu010_keys.py) reconciles NCBI SRA and [ENA](https://www.ebi.ac.uk/ena/browser/view/PRJNA1273890) on all 838 runs across these three projects. Among the 44 single-cell RNA records, the library field has 41 unique names. Every name occurs as a different record’s sample alias. Substituting library for sample would preserve the submitted arm and day on just ten records. Twelve disagree on arm only, twelve on day only and ten on both. These are different fields. The discrepancy is insufficient evidence of a sample swap.

### What the author archive establishes

The [Zenodo v1.0.0 code](https://doi.org/10.5281/zenodo.16618571) was inspected as text. Under `Vaccitech_Paper/`, lines 462–467 of `old/comparison_of_influenza_MAGICAL_results.R` contain six historical high or low comments matching six archive isolate codes. All six have one placebo sample at each time. The 12 aliquots match the list in `home/Bulk_RNA-Seq/11.compare_correlations_between_scRNA_and_naive.R`, line 116. That secondary list supports the sample correspondence only. The comments lack a verified final group assignment, measured amount or date. They are quarantined from the clinical tables. No category was inferred for any other record.

The analysis requires inputs absent from the archive. `home/00.setup.R` refers to `Vaccitech_Original_Metadata_Sheet.csv` and `all_metadata_sheet.tsv`. `home/Overall_Metadata/01.generate_metadata_sheet.R` uses aliquot and subject fields, then a clinical subject and value. `home/extra_functions/bulk_RNA_analysis_helper.R` reads `bulk_RNA_viral_load.tsv` and selects `QPCRAUC`. Neither the [parent appendix](https://ars.els-cdn.com/content/image/1-s2.0-S2666524724000247-mmc1.pdf) nor the feature tables [S3](https://ars.els-cdn.com/content/image/1-s2.0-S2211124725010836-mmc2.xlsx) and [S4](https://ars.els-cdn.com/content/image/1-s2.0-S2211124725010836-mmc3.xlsx) supplied the missing translation. The related [cell annotations](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE306525) did not establish one either.

[Dryad version 9](https://doi.org/10.5061/dryad.rr4xgxdgt) lists `admb.xlsx` as a microbiology workbook. The [directory](https://datadryad.org/api/v2/versions/333988/files) supplies the [expected length and hash](../data/review/history/2026-12-27.5/visits/clinical_listing.json). Its contents were unavailable under the repository’s [sign-in requirement](https://blog.datadryad.org/2026/12/18/bots-force-dryad-to-require-log-in-to-download-open-data/). Even a verified download would still require an explicit assay-to-clinical key.

**What would resolve this** is an approved coded map from public sample or count-column to subject, period, day, arm and QC inclusion, with actual pairs and clarification of the library field. It must connect to a clinical table with the corresponding subject and visit, scale, units, and missing or censored result flags. Reproducing the course-level analysis additionally needs the final cumulative values and definitions. The private package includes an unsent request for those fields. The [C174 judgment](../catalog/risk-of-bias.html#C174) remains indeterminate.

## Duke DEE2

### From the published table to the expression index

[Huang and colleagues](https://pmc.ncbi.nlm.nih.gov/articles/PMC3161909/) report serial blood expression and nasal wash results for 17 participants. [Table S2A](https://doi.org/10.1371/journal.pgen.1002234.s020) is the clinical source. Panel B contains serology and is excluded. The caption describes nine days. The ten labeled table columns run from day −2 through day 7. All 170 cells are retained. Two independent PDF parsers must agree on the columns, participant keys and values, including a split label and overprinted text. A separate check using PDFium glyph positions reproduced every cell.

The published codes match the influenza subset of [GSE17156](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE17156). Within each deposited study group, we used the documented label format, normalizing case and numeric zero padding. The [source reader](../scripts/linkage_sources.py) checks the accession, cohort, original sample fields, counts and expression columns. In the mixed deposit only H3N2 DEE2 is eligible. A matching ordinal in another cohort never qualifies.

To verify the participant translation, we compared the size and SHA-256 of the decompressed human microarray files for all **924** candidate samples. Each participant has at least one identical array in each older series and the combined series, with the same code. No discordant code was found. A shared publication alone did not establish these links.

| Deposit | Coded arrays checked | Relation to GSE73072 |
| --- | ---: | --- |
| [GSE73072](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) | 355 | Unique DEE2 reference arrays among 1,700 retained influenza rows |
| [GSE17156](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE17156) | 34 | 34 identical. The baseline label maps to hour −23 for 16, hour 0 for one |
| [GSE30550](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE30550) | 268 | 267 identical. One hour-29 array has a verified participant only |
| [GSE52428](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE52428) | 267 | All 267 H3N2 arrays identical. The H1N1 subset is separate |

The [HR-VILAGE derivative](https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M/tree/c68349578b97af04d1102eac5ad9f30f85362c53) repeats 355 reference sample IDs with consistent time and episode labels. The private release table contains 569 earlier records and those 355 derivative records. Neither set adds participants. Original release times remain separate, including half-hour and rounded labels. The clinical file uses the existing within-collection episode and sample keys. No demographics, symptoms, shedding patterns, gene expression similarity, plot order or inferred identities were used to match people.

### What can be paired

The table identifies a nasal wash titer under virus isolation. It omits units. The [companion report](#duke-titer-units-and-collection-times) supplies the scale for a subset.

| Table result | All 170 | Scheduled follow-up | Reference pairs | No scheduled RNA draw |
| --- | ---: | ---: | ---: | ---: |
| Reported numerical point | 34 | 33 | 0 | 1 |
| Below an explicit upper limit | 85 | 85 | 0 | 0 |
| Reported as none detected | 51 | 0 | 34 | 17 |
| Total | 170 | 118 | 34 | 18 |

The pairing is a **retrospective, nominal schedule choice**. [Liu Figure 2a and 2c](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/#Fig2) illustrate separate daily titer and RNA-related time grids. We used the grid labels only. The study's modeling subset, heatmap row order and colors do not determine any clinical value or identity.

- For follow-up days 1 to 7, use one prespecified GSE73072 hour per day, respectively 22, 46, 70, 94, 118, 142 and 166. These are two hours earlier on the nominal grid than 24, 48, 72, 96, 120, 144 and 168. Actual clock times, specimen simultaneity and an exact two-hour biological lag are unknown.
- For reference days −1 and 0, pair hours −23 and 0 separately. Leave the clinical hour and time difference blank. Day −2 has no paired RNA draw. Never infer a visit from the word “baseline” alone.
- Only one RNA sample may point to a clinical result. Of 119 follow-up observations, 118 pair by schedule. Sixteen people have all seven pairs. The remaining day-6 numerical result stays unpaired. Thirteen people contribute the 33 numeric pairs. The other 85 pairs carry the limit as reported. No daily observation is copied to adjacent draws.
- The full participant series is the primary link. The optional schedule table is unsuitable for claims that the two specimens were obtained together. Neither series implies that every challenged person became infected.

[Huang](../catalog/risk-of-bias.html#J069) and [Davenport](../catalog/risk-of-bias.html#J047) received “Some concerns” for the selected outcomes. These ratings concern the published results. They do not grade this new linkage. No prior quality, assignment or permission decision has been promoted.

### Duke titer units and collection times

**The best-supported scale is log₁₀ TCID₅₀/mL.** [Sobel Leonard et al., Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC5126380/#T1) report the amount in each nasal wash on that scale. We used the last column, distinct from the column for the challenge dose. All 12 quantities from seven people agree exactly with [Huang Table S2A](https://doi.org/10.1371/journal.pgen.1002234.s020) after matching the published study codes and days. The companion article cites Huang in its description of the study. We used POLIS record P0453 in the [linkage ledger](../catalog/linkage-records.csv) as supporting evidence for DEE2. It adds no new cohort.

| Evidence within the same 17 people | Numeric follow-up pairs | People | People with at least two pairs |
| --- | ---: | ---: | ---: |
| Original schedule | 33 | 13 | 11 |
| Also printed with explicit units | 12 | 7 | 4 |
| Also matched by the reported specimen hour | 9 | 6 | 3 |

The rows are nested. The 12 nasal specimens were selected for a separate analysis. Their agreement supports interpreting the other 21 paired amounts, the single unpaired amount and the upper limits on the same scale by inference. It cannot establish representativeness or independently verify every measurement. The 85 upper limits retain their original bounds, including one that differs from the others. The 51 nondetections have no numeric value. Do not log the values again, convert an infectious titer to RNA copies or substitute zeros.

**What the times mean.** [Zaas et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC2852511/) describe quantitative culture and daily washes. [Huang’s methods](https://journals.plos.org/plosgenetics/article?id=10.1371/journal.pgen.1002234) also discuss PCR. The match to the explicit quantity column resolves the scale for the reprinted subset. Neither paper gives paired collection timestamps.

- The [original expression release](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE30550), [Woods release](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE52428) and [combined release](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) use different labels for identical blood arrays. For example, the first follow-up is labeled 21, 21.5 and 22 hours respectively. We recovered fractional labels from identical GSE52428 arrays for 67 of the 118 scheduled pairs. No fractional label was imputed for the others.
- The [companion paper’s archive interval](https://pmc.ncbi.nlm.nih.gov/articles/PMC5126380/#sec2-8) identifies 13 metadata records. Excluding the reference leaves 12 nasal washes. NCBI BioSample and ENA agree on the relevant fields. Both present the same submission. The collection date gives only the year. The specimen description supplies an elapsed hour and study day.
- For nine numeric pairs the short subject code, study day, specimen labels and fractional blood and nasal hours agree. These are matches by **reported hour**. Neither source establishes that these were actual clock times or that the two specimens were taken simultaneously. The two-hour offset in the original schedule is calculated from whole-hour labels and nominal day boundaries. It is not an observed lag.
- Two records use a longer subject code. Removing a leading digit would fit the other aliases, but we have no verified translation. Neither receives a nasal hour. A third record has day 6 in the paper, alias and isolate, while the description says day 1. The titer stays on its published day and the nasal hour is withheld.
- The companion paper and specimen archive report 2008. [Liu Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/#Tab1) lists 2009. Both labels remain as reported. The date discrepancy needs clarification. We used explicit publication references, study codes, days and identical human array files to establish the links. No linkage was selected by looking for similar titers.

The [aggregate check](../data/review/history/2026-12-27.7/duke/audit.json) and [source receipts](../data/review/history/2026-12-27.7/duke/sources.csv) are public. The source table and sample descriptions were compared programmatically. No person has verified this interpretation. The nine matches support cautious exploratory work. They do not establish an exact temporal relationship, low risk of bias or comparability with the Walters qPCR scale.

## Separate vaccine follow-up

[Costa-Martins and colleagues](https://pmc.ncbi.nlm.nih.gov/articles/PMC8714852/) studied live attenuated vaccine shedding. The GEO matrix and the [authors’ count matrix](https://github.com/csbl-br/Mucosal_transcriptome_LAIV_shedding/tree/b8572e4ecf8c8ae01743996d8dc96db34d194ca7/data/raw) were byte-identical after decompression. Each of the 82 submitted baseline RNA titles contains one code matching exactly one matrix column and one row of the authors’ [clinical table](https://github.com/csbl-br/Mucosal_transcriptome_LAIV_shedding/blob/b8572e4ecf8c8ae01743996d8dc96db34d194ca7/data/raw/masterdatafile.tsv). The matrix has 60,675 feature rows. The [correction](https://pmc.ncbi.nlm.nih.gov/articles/PMC8861827/) concerns the color scale and symbol shapes in Figure 3B. No values were read from the plot.

The six fields per person are three component-specific results at each of two follow-ups, on the authors’ log10 EID50 equivalent per mL scale. The paper describes assigning negative results to component-specific floors, rounded in the article. The released values include **284 above-floor entries**, **207 exact repetitions of the corresponding floor code** and **one below-floor entry** flagged for clarification. A floor match is consistent with that coding rule. We did not independently establish each test's positivity. Only above-floor values populate the separate numeric field. The original coding remains intact. Do not sum components, infer RNA at follow-up, or treat 492 entries as independent people.

This record remains ancillary. The [GEO eligibility decision](../catalog/assessments.csv) excluded the series for lack of repeated host measurements. The linked paper was set aside at stricter confirmation because assignment was unclear. An exact file match does not resolve either issue.

The [other Gambian blood series](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE128224) has no shared participant code among its 26 pairs and these 82 names. [Hao et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC12490229/) describe another integrated analysis. Its [244-row archive](https://doi.org/10.5281/zenodo.14719593) records six binary shedding fields. The [four baseline RNA matrices](https://doi.org/10.5281/zenodo.15224712) and integrated archive have no exact code match to the quantitative table. Shared geography, laboratory, study population or article authors cannot resolve these codes. The cohorts may overlap.

## What is still missing

The [resource ledger](../catalog/linkage-series.csv) records the evidence, scope and remaining verification for each targeted release. A paper can report viral load without releasing values keyed to its transcriptomes.

| Source | What was available | What would resolve the link |
| --- | --- | --- |
| [FLU010](#flu010) · P0013 | Record-level RNA and companion assay metadata, a historical subset and a clinical file listing | Approved clinical table, coded participant and visit translation, final QC list and documented pairs. |
| [Walters 2025](#walters-2025) · P0016 | Participant and day links verified | Verify zero codes, the 148-test denominator, original transformation, specimen times and figure subsets. |
| [Oxford](https://pmc.ncbi.nlm.nih.gov/articles/PMC3369564/#CIS327TB1) · P0005 | Daily quantities use volunteer numbers. The expression study uses letters and an any-shedding flag. | A documented number-to-letter map, visit definitions and an explanation of blank titer cells. |
| [Muller](https://pmc.ncbi.nlm.nih.gov/articles/PMC5465537/#Fig1) · P0006 | Clinical heatmap rows have no participant codes. Sample and symptom workbooks carry no corresponding quantitative column. | A keyed daily virology file. Do not match by symptom profile. |
| [Imperial](https://zenodo.org/records/19682965) · P0008 and P0012 | The integrated file requires authorization. Exposure, detection and plotted trajectories do not resolve the blood sample map. | An approved clinical file with parent trial, person, compartment, units and time. |
| [Nasal vaccine study](https://pmc.ncbi.nlm.nih.gov/articles/PMC10697962/) · P0099 | The workbook gives 40 trajectories per plotted component. The RNA subset has 42 samples. | Documented links between workbook columns and RNA participants. Column order is insufficient. |

No restricted files were obtained and no external requests were sent to investigators. Availability and permission for analysis or redistribution remain distinct.

## Coverage and limits

This was a retrospective availability and file linkage assessment, with programmatic cross-checks. It was not prospectively registered or reviewed by a person. It leaves the selection ledger, earlier publication notices, risk-of-bias assessments and search benchmarks in force.

- The [record ledger](../catalog/linkage-records.csv) covers all **1,215 POLIS IDs**. These are 99 original entries, two shortlist groups, 641 individual records and 473 additional reports. They include candidate, excluded, provisional and overlapping evidence. A study-specific note is available for 46 IDs. A further 25 inherit a finding from a directly associated resource. The remaining 1,144 received record screening only.
- The [2,699 screening receipts](../data/review/history/2026-12-27.4/linkage/screen.csv) cover those 99 entries, 771 original inclusions before later eligibility rechecks, 473 additional reports, 1,029 controlled review entries, 169 GEO series and 158 trial registrations. These streams overlap. They do not count independent people or studies. The 771 materials include 11 full articles, 246 excerpts, 308 abstracts, 110 registry records, 93 repository records and three web pages. For the 1,029 controlled entries, 306 had article text and excerpts, 541 had abstracts and excerpts, 179 had citations with available excerpts and three had other excerpts.
- The [screening script](../scripts/linkage_screen.py) flags host RNA, clinical assay or viral terminology and exposure descriptions. It includes synonyms such as transcriptome, microarray, shedding and PCR. These are search cues and can match unrelated assays. All 30 main records with both RNA and virology terms have specific study notes. A missing term in a short source cannot rule out measurements elsewhere.
- The 129 primary GEO records cover named releases and GSE strings in the original inventory and main and additional report material. We also checked 40 archived series. The 41,732 sample annotations are submissions, including duplicates and other exposure groups. The screen examined titles, descriptions, sample sources and submitted characteristics where available. Only GSE61754 triggered the specific virology term screen. That flag reports any shedding. Quantitative links came from companion material.
- The additional [controlled citation check](../data/review/history/2026-12-27.4/linkage/mentions.csv) covers 73 more GSE-like strings, including 57 series descriptions, 12 GDS summaries and four unresolved strings. GSE5428 and GSE73032 point to unrelated organisms. Some numbers run together with reference markers. No guessed correction was used. These strings do not expand the set of study releases.
- The registration check covered ClinicalTrials.gov identifiers in the original study entries and main inclusions, plus three companion trial references. It used the title, summary, outcomes, result availability and individual data sharing fields. Of 158 records, 76 indicate planned sharing, 31 indicate no sharing, two were undecided and 49 did not specify. None of these statements constitutes a matching file or permission.
- The resource ledger is the union of 70 distinct named resources in the [release register](../data/releases.csv) or [host inventory](../catalog/host-inventory.csv), 169 GEO series and the two ancillary Zenodo deposits. This gives **215 distinct resources**, 87 with targeted notes and 128 with metadata screening only. Accessions, related reports, derivative archives and repeated groups can describe the same material. A cited accession is only a pointer until the membership is established.

The [44 supporting source receipts](../data/review/history/2026-12-27.4/linkage/support.csv) index selected additional publications, supplements and repository records. A digest identifies captured bytes. It cannot certify interpretation. Access restrictions, unresolved identifiers, changes to live databases and unpublished material limit how broadly to interpret negative searches.

## Verification and private use

The [freeze](../data/review/history/2026-12-27.4/linkage/freeze.json) pins the underlying review versions and file hashes. The [public build](../scripts/linkage_report.py) reconciles the current catalog IDs, source assignments, controlled panel, registry and GEO coverage, sample totals, clinical dispositions and common-time status. It does not fetch or publish participant records. From a public checkout, run the following.

```sh
python3 scripts/build.py --check
python3 -m unittest discover -s tests -p 'test_linkage.py'
python3 -m unittest discover -s tests -p 'test_visits.py'
python3 -m unittest discover -s tests -p 'test_walters_measurement.py'
python3 -m unittest discover -s tests -p 'test_duke_measurement.py'
python3 scripts/verify_manifest.py
```

The [frozen local inputs](../data/review/history/2026-12-27.4/linkage/files.csv) and [host fingerprints](../data/review/history/2026-12-27.4/linkage/lock.json) support a separate private replay. The verified collection was assembled at edition 2026-12-26.28, commit `b6dbf5e857c8983415d51a316a4d216c48cc8819`. The original source maps, collection and their manifests must belong together. A binary rebuild can differ. The linkage requires the reviewed sample and mapping CSV fingerprints and checks the input manifests. The host verifier must run with the edition that produced those inputs. Never change an edition label to make an old build pass.

For an authorized local replay, first follow the [host collection protocol](host-collection.md#reproduce-privately). Use Python 3.12 with `pdfplumber==0.11.9` and `pypdf==6.21.4` for the separate linkage command. Supply a private directory for source files and a new destination. The optional `--fetch` reads about 172 MB of pinned inputs and another 2.06 GB of compressed human array data for verification. Array payloads are discarded after hashing. The cache keeps a private receipt of 924 hashes. An interrupted download can resume after its last complete batch. Only the final receipt matching the pinned digest is accepted. An updated file, a missing array, an ambiguous code or inconsistent counts will stop the build.

```sh
umask 077
python scripts/linkage_data.py --inputs .work/linkage-inputs --fetch \
  --first .work/build-first --collection .work/collection --out .work/links
python scripts/linkage_data.py --inputs .work/linkage-inputs --verify \
  --first .work/build-first --collection .work/collection --out .work/links
```

Omit `--fetch` for a provisioned cache. The verifier re-extracts the tables, joins them, checks the [aggregate report](../data/review/history/2026-12-27.4/linkage/results.json) and compares every private file byte for byte. It never edits the host file. The optional `python scripts/linkage_screen.py --evidence .work/screen-evidence` separately checks archived source material supplied by the custodian under its SHA-256 filenames. Public aggregate replay cannot independently verify the private clinical cells, PDF interpretation or access terms.

### Replaying the visit review

The [visit freeze](../data/review/history/2026-12-27.5/visits/freeze.json) adds [16 pinned input files or metadata projections](../data/review/history/2026-12-27.5/visits/files.csv), [14 supporting source receipts](../data/review/history/2026-12-27.5/visits/support.csv) and a [new aggregate result](../data/review/history/2026-12-27.5/visits/results.json). It updates only the [two study findings](../data/review/history/2026-12-27.5/visits/studies.csv) and [six resource findings](../data/review/history/2026-12-27.5/visits/findings.csv). The archived first pass stays unchanged.

After the prior linkage build, use separate owner-only paths. The second command compares a fresh reconstruction against every output byte. Omit `--fetch` for a previously populated input folder. The code requires the original, checked `SHA256SUMS` for the prior private package.

```sh
umask 077
python scripts/visit_data.py --measurement-review --inputs .work/visit-inputs --fetch \
  --collection .work/collection --first .work/build-first \
  --previous .work/links --out .work/visit-links
python scripts/visit_data.py --measurement-review --inputs .work/visit-inputs --verify \
  --collection .work/collection --first .work/build-first \
  --previous .work/links --out .work/visit-links
```

With `--measurement-review` the build also verifies the [measurement archive](../data/review/history/2026-12-27.6/measurement/freeze.json) and adds the scale annotation, aggregate audit and updated unsent request. Omit that option on both commands to replay the original 2026-12-27.5 package. To check only S1 and S16, place the [pinned files](../data/review/history/2026-12-27.5/visits/files.csv) named `w-S1.xlsx` and `w-S16.xlsx` in a private folder and run `python scripts/walters_measurement.py --inputs .work/visit-inputs`. This command rechecks the worksheets offline. The figure readings require separate visual inspection.

The [source reader](../scripts/visit_sources.py) sorts ENA reports by run. It uses the direct BioProject links to BioSample and filters SRA experiment packages to each exact project. The input hashes for those responses cover field projections sorted by accession. Original GEO files, supplements and the author archive use the downloaded bytes. Two independent downloads reproduced all 16 hashes. The clinical workbook on Dryad is outside this fetch. The public [consistency checks](../scripts/visit_report.py) use aggregate data only.

### Replaying the Duke measurement review

Use the verified linkage inputs and the Walters measurement release above. The [source reader](../scripts/duke_sources.py) checks the article XML against the printed clinical table, restricts archive metadata to the article’s interval, checks the fields at both portals and retains three fields for the 12 clinical descriptions. No sequence files are needed. The [review](../scripts/duke_measurement.py) re-reads Huang, checks the earlier array hashes, compares the source labels and appends evidence without changing the original clinical files. Only the two companion documents and a private metadata projection are cached by this step.

```sh
umask 077
python scripts/duke_measurement.py --inputs .work/duke-inputs --fetch \
  --original .work/linkage-inputs --previous .work/visit-links --out .work/duke-links
python scripts/duke_measurement.py --inputs .work/duke-inputs --verify \
  --original .work/linkage-inputs --previous .work/visit-links --out .work/duke-links
```

The second command is offline. If the projection changes, keep the prior version and review the difference. A match by reported hour is a subset of scheduled pairs and never increments the verified simultaneous count.

### Using the combined private output

| Private output | Safe use |
| --- | --- |
| `collection_links.csv` | One row per `POLIS.h5ad` observation, same order. Join on unique `sample_key`. Empty episode or clinical keys indicate no verified link at that level. |
| `walters_measurement.json` | Aggregate workbook checks and figure observations. Distinguish the documented scale from unverified coding and test counts. |
| `walters_series.csv` | One clinical row per person and day. Preserve the raw string, zero flag and tissue-specific strict sample keys. A pair of tissue keys still represents one observation. The `complete_both_strict` flag marks all 216 visits for the 54 people with both tissues on all four days. |
| `walters_samples.csv` | All 617 RNA records, including flagged repeats and day 5 without a clinical result. |
| `walters_strict_pairs.csv` | 541 RNA rows with matched visits. Count by `clinical_key` for unique clinical observations. |
| `flu010_assays.csv` | 799 submitted RNA records with verified archive fields. No clinical values or inferred subjects. |
| `flu010_excluded_comments.csv` | Quarantined historical notes. Exclude every row from analysis. |
| `flu010_request.md` and `walters_request.md` | Unsent drafts for clinical key and measurement clarification. |
| `duke_evidence.csv` | Join once on `clinical_key`. Read `scale_evidence` before using `supported_scale`. Only `same_reported_hour` supplies a nasal hour. All original schedule labels and qualifiers remain separate. |
| `duke_measurement.json` and `duke_request.md` | Aggregate unit and hour checks plus an unsent request for the unresolved coding and timestamp evidence. |
| `duke_series.csv` | Each `episode_key` and `clinical_day` occurs once. Includes every unmatched day, the source string, a qualifier and separate numeric and bound fields. |
| `duke_schedule.csv` | Each `sample_key` and `clinical_key` occurs at most once. Use `relation` to distinguish follow-up and reference draws. Joining two repeated tables on participant alone multiplies rows. |
| `duke_releases.csv` | Within each accession, `source_sample` identifies the original record. Keep original visit labels even if nominal hours differ. |
| `vaccine_followup.csv` | One row per baseline sample, vaccine component and subsequent day. `count_column` identifies a column of the companion count matrix. A future result does not describe the baseline visit. |
| `README.md`, `summary.json` and `SHA256SUMS` | Local data dictionary, count checks and file integrity. No interpretation or distribution rights are implied. |

Keep all private results outside version control. For a new source, verify the measurement, coding, population, trial, pairing keys and time origin again. Archive changes in a new review version. Never overwrite a frozen decision or extrapolate a finding from one release to an entire study family.
