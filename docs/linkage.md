# Linking viral measurements to host RNA

**27 December 2026 · Edition 2026-12-27.4** · [Search records and resources](../catalog/linkage.html) · [All POLIS IDs](../catalog/linkage-records.csv) · [All resources](../catalog/linkage-series.csv) · [Counts](../catalog/linkage-summary.json) · [Controlled sources](../catalog/viral-load.md)

One controlled cohort in the [combined collection](host-collection.md) has a verified series of quantitative viral measurements linked by participant. A separate vaccination cohort has later shedding measurements linked to baseline RNA. **No common collection timestamp was verified for an RNA sample and a viral measurement.** Neither linkage establishes eligibility for a new analysis. Individual values and identifier maps stay private.

| Source | What is linked | What the timing allows |
| --- | --- | --- |
| [Duke DEE2, P0001](../catalog/evidence.md#P0001) · [GSE73072](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) | 17 people, 355 blood RNA observations and 170 nasal wash results | 118 scheduled follow-up pairs, 34 reference-day pairs, 203 additional RNA samples linked to the person only |
| [The Gambia, P0552](https://pubmed.ncbi.nlm.nih.gov/35028607/) · [GSE159884](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE159884) | 82 baseline nasal RNA samples, 164 later visits and 492 component results | One pre-vaccination expression time, shedding on days 2 and 7. Outside the combined file |
| Remaining combined collection | 5,186 RNA rows with no verified quantitative series, including 2,824 controlled-group and 2,362 vaccination rows | Missing evidence does not establish a negative result or absence of testing |

The first two rows have different exposures, tissue combinations, timing, and outcome scales. Never pool their denominators. Counts of rows, visits, people, publications and database records answer different questions.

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

The table identifies the measurement as a nasal wash titer under virus isolation. The publication also discusses PCR. The exact units for the table are unresolved. Preserve the original scale. Do not convert a titer into RNA copies, interpret an upper bound as an exact value, or silently replace a nondetection by zero.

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

## Separate vaccine follow-up

[Costa-Martins and colleagues](https://pmc.ncbi.nlm.nih.gov/articles/PMC8714852/) studied live attenuated vaccine shedding. The GEO matrix and the [authors’ count matrix](https://github.com/csbl-br/Mucosal_transcriptome_LAIV_shedding/tree/b8572e4ecf8c8ae01743996d8dc96db34d194ca7/data/raw) were byte-identical after decompression. Each of the 82 submitted baseline RNA titles contains one code matching exactly one matrix column and one row of the authors’ [clinical table](https://github.com/csbl-br/Mucosal_transcriptome_LAIV_shedding/blob/b8572e4ecf8c8ae01743996d8dc96db34d194ca7/data/raw/masterdatafile.tsv). The matrix has 60,675 feature rows. The [correction](https://pmc.ncbi.nlm.nih.gov/articles/PMC8861827/) concerns the color scale and symbol shapes in Figure 3B. No values were read from the plot.

The six fields per person are three component-specific results at each of two follow-ups, on the authors’ log10 EID50 equivalent per mL scale. The paper describes assigning negative results to component-specific floors, rounded in the article. The released values include **284 above-floor entries**, **207 exact repetitions of the corresponding floor code** and **one below-floor entry** flagged for clarification. A floor match is consistent with that coding rule. We did not independently establish each test's positivity. Only above-floor values populate the separate numeric field. The original coding remains intact. Do not sum components, infer RNA at follow-up, or treat 492 entries as independent people.

This record remains ancillary. The [GEO eligibility decision](../catalog/assessments.csv) excluded the series for lack of repeated host measurements. The linked paper was set aside at stricter confirmation because assignment was unclear. An exact file match does not resolve either issue.

The [other Gambian blood series](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE128224) has no shared participant code among its 26 pairs and these 82 names. [Hao et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC12490229/) describe another integrated analysis. Its [244-row archive](https://doi.org/10.5281/zenodo.14719593) records six binary shedding fields. The [four baseline RNA matrices](https://doi.org/10.5281/zenodo.15224712) and integrated archive have no exact code match to the quantitative table. Shared geography, laboratory, study population or article authors cannot resolve these codes. The cohorts may overlap.

## What is still missing

The [resource ledger](../catalog/linkage-series.csv) records the evidence, scope and remaining verification for each targeted release. A paper can report viral load without releasing values keyed to its transcriptomes.

| Source | What was available | What would resolve the link |
| --- | --- | --- |
| [FLU010](https://pubmed.ncbi.nlm.nih.gov/40966076/) · P0013 | The main single-cell result is placebo only. The parent trial has both arms. Cumulative PCR burden and strata cannot substitute for an individual visit. The [clinical deposit](https://doi.org/10.5061/dryad.rr4xgxdgt) lists a microbiology workbook. Its contents could not be verified. | Permitted clinical table, subject translation, sampling times and actual assay pairs. Keep the [bulk and single-cell samples](../catalog/flu010-annotations.csv) separate. |
| [NIH 2019 cohorts](https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/#F3) · P0016 | Peak nasal viral RNA is reported. Data file S16 was unavailable for verification. The two tissues share participants. | Inspect the original individual file and establish whether it supplies serial values or a peak, identifiers, units and times. Count a clinical observation once across tissues. |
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

| Private output | Safe use |
| --- | --- |
| `collection_links.csv` | One row per `POLIS.h5ad` observation, same order. Join on unique `sample_key`. Empty episode or clinical keys indicate no verified link at that level. |
| `duke_series.csv` | Each `episode_key` and `clinical_day` occurs once. Includes every unmatched day, the source string, a qualifier and separate numeric and bound fields. |
| `duke_schedule.csv` | Each `sample_key` and `clinical_key` occurs at most once. Use `relation` to distinguish follow-up and reference draws. Joining two repeated tables on participant alone multiplies rows. |
| `duke_releases.csv` | Within each accession, `source_sample` identifies the original record. Keep original visit labels even if nominal hours differ. |
| `vaccine_followup.csv` | One row per baseline sample, vaccine component and subsequent day. `count_column` identifies a column of the companion count matrix. A future result does not describe the baseline visit. |
| `README.md`, `summary.json` and `SHA256SUMS` | Local data dictionary, count checks and file integrity. No interpretation or distribution rights are implied. |

Keep all private results outside version control. For a new source, verify the measurement, coding, population, trial, pairing keys and time origin again. Archive changes in a new review version. Never overwrite a frozen decision or extrapolate a finding from one release to an entire study family.
