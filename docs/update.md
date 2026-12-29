# Rebuild, refresh and publish

A frozen edition is reproducible offline. A live database query can return different records tomorrow. Keep both results, examine the changes and record a new edition only after review. All commands below run from the repository root. `.work/` is ignored by Git. No process schedules or publishes updates automatically.

The [RNA-only review](rna-quality.md#reproduction) freezes the current technical shortlist. The public rebuild checks aggregates, membership and links to upstream measurement audits. Run the optional local replay to reproduce the sample-level checks. Preserve earlier editions when changing the collection, cohort rules or thresholds.

## Refresh RNA provenance

Start with the [independent review](rna-adjudication.md). Run `python3 -B scripts/rna_adjudication.py --check` for offline verification of the aggregate records. The public build checks the underlying [2026-12-28.3 review](rna-provenance.md) and the [current review receipt](../data/review/history/2026-12-28.4/rna-adjudication/review.json). No private inputs are needed for that check.

### Check for changes

Use Python 3.10 or newer, HTTPS and curl. Each refresh writes to a new owner-only directory. No automation or automatic promotion is enabled.

```sh
umask 077
run=.work/rna-check-$(date -u +%Y%m%dT%H%M%SZ)
python3 -B scripts/rna_watch.py --refresh "$run"
python3 -B scripts/rna_watch.py --replay "$run"
```

Users with the installed research clients can append `--clients "$skills_root"` to the refresh command. Use the Python environment for those clients. The argument is the parent of `clinicaltrials-skill` and `biostudies-arrayexpress-skill`. Otherwise the same public records are fetched directly. Replay needs no network or external clients.

- **Exit 0** means all monitored signatures match the named edition. The [current baseline](../data/review/history/2026-12-28.4/rna-adjudication/watch.json) covers **68 sources**. Historical 42-source captures can be replayed against their original signature. A historical replay cannot satisfy the current release check.
- **Exit 2** requires inspection of `changes.csv`. A new, edited or missing article has its own row. An unreachable or malformed source is recorded as unavailable. A failed search does not generate spurious article deletions. Invalid receipts or changed captures fail verification.
- Keep the manifest, summary, change queue and source objects together in private storage. The monitor examines seven GEO headers, seven trial records, four protocol or analysis documents, BioStudies and ENA, the DREAM dictionary and access status, secondary Duke metadata, three ImmPort studies, seven Europe PMC queries and 20 PMC inventories. The archive and metadata checks leave the expression matrices untouched.
- The four focused searches cover series, registrations, aliases, protocol IDs and named papers. Resolve overlaps by source and identifier. The remaining queries check 19 anchor records, three notices and one publication bridge. Recheck authors, identifiers, versions, access, titles, abstracts and correction relationships including their notes. Citation-count changes alone are ignored.
- Read new material and verify manual sources in the [evidence register](../data/review/history/2026-12-28.4/rna-adjudication/evidence.csv), including the thesis and final trial paper. A matching signature cannot detect every revision on an unmonitored website. The full discovery workflow below is needed for a comprehensive search update.

### Adjudicate changes

Preserve earlier directories and ballots. Apply the [protocol](../data/review/history/2026-12-28.4/rna-adjudication/protocol.json) to a new dated directory. Give new records to separate screeners before sharing dispositions. Recheck disagreements, previous evidence and version links. Search accessible article text for buried identifiers, then inspect the relevant passages, tables and source data. Reconcile study membership, allocation, receipt, follow-up, deposited histories, selected profiles and paired observations separately.

Use the [reopening criteria](../data/review/history/2026-12-28.4/rna-adjudication/actions.csv) to record each ruling and what remains uncertain. Record reviewer roles, access limitations and the effect on analysis. For any material change, compare selections, reference labels, technical keys and all matrix views before issuing new source signatures and a receipt. Never let a successful key match, a publication update or an aggregate count silently change an assignment.

### Reproduce a private companion

The companion links to the existing analysis folder. Use the POLIS host environment. The evidence library holds exactly the unique objects listed by nonempty `object_sha256` in the current [screen](../data/review/history/2026-12-28.4/rna-adjudication/screen.csv) and evidence register. Its filenames are the 64-character SHA-256 digests. The 118 objects include a limited trial preview and captured source workbooks. Re-fetching a changed website cannot reconstruct the archived bytes. The initial screening capture is recorded in the public receipt. The private receipt identifies the final 68-source capture used to reproduce that specific build. Use the same saved capture for an exact replay.

```sh
analysis=.work/deliverables/POLIS-RNA-analysis-2026-12-28
library=.work/rna-independent-2026-12-28/library
out=.work/deliverables/POLIS-RNA-review-$(date -u +%Y%m%dT%H%M%SZ)
python3 -B scripts/rna_adjudication.py --capture "$run" --bundle "$analysis" --evidence "$library" --out "$out"
python3 -B scripts/rna_adjudication.py --capture "$run" --bundle "$analysis" --evidence "$library" --verify "$out"
python3 -B "$out/review.py" --view paired --omit-open
```

Keep matrices, the evidence library, source keys and every sample-level table private. The reader checks the requested matrix, the review table, sample alignment and owner-only permissions on POSIX. The [analysis guide](rna-adjudication.md) describes the nullable fields and the visits whose elapsed times remain unverified. The earlier review's own verification command remains available for that historical release.

### Assess future Duke and Imperial keys locally

Use the original saved inspection to assess a newly authorized, deidentified key against that version. Separately refresh public evidence before adjudication. The candidate CSV must contain exactly `source_key,assignment` in that order, with owner-only permissions. It must have no names, dates, outcomes or unrelated fields. Use the source-provided key exactly. Do not derive an assignment from an identifier pattern.

```sh
python3 -B scripts/rna_resolution.py --bundle "$analysis" --capture "$run" --assess .work/authorized/imperial.csv --study P0012
python3 -B scripts/rna_resolution.py --bundle "$analysis" --capture "$run" --assess .work/authorized/dee5.csv --study P0004
```

- **P0012** expects exact BioStudies Source Names and an explicit NCT02755948 or NCT04204993. All 119 source rows and all 18 histories must be covered. Both parents must be represented. For distinct histories, check the H3N2 limits of 10 and 20 respectively. Confirm that histories represent distinct participants before relying on the limits. A documented partition can be expanded only after its relationship to named samples has been verified.
- **P0004** expects exact CEL basenames with the extension and the published DREAM `EARLYTX` codes 0 or 1. At least one exact technical key is needed per history because the variable is participant-level. Coverage of 21 histories and agreement with 14 early and seven standard are checks on a supplied key. Neither establishes that the key is genuine. Reassess timing separately.
- The command prints only aggregate coverage and does not write assignments. A partial or inconsistent distribution exits 2. Duplicates, unknowns, conflicting codes within a history and extraneous columns fail. A successful check means eligible for source review. Preserve the original evidence, data-use terms, authority, version and field definitions. No status changes automatically. VAX-010 needs a documented trial reconciliation and DEE4 needs an applicable individual field before any change.

## 1. Verify an existing edition

Use Python 3.10 or newer. The build and unit tests use only the standard library. To cite or rerun an older edition, first check out the corresponding Git commit in a clean clone and record its full hash.

```sh
git rev-parse HEAD
python3 scripts/build.py --check
python3 -m unittest discover -s tests
```

`make check` runs the last two commands. `make verify` also reconstructs the December amendments, checks both supplementary attempts and rehashes the manifest offline. For the complete December checks use `make verify-edition`. A full clone can also reproduce the [curated table changes](../data/review/history/2026-12-22.2/curation.csv) with `python3 scripts/audit_migration.py --check`. Run `python3 scripts/audit_frame.py --check-transition` to verify the 23 December ID mapping, source links, prior triage and retention of earlier records. See the [verification record](verification.md) for the results, limitations and release responsibilities. From a staged tree or a fresh clone, use `python3 scripts/verify_manifest.py --tracked` to check the Git file list as well. `--check` performs validation and byte-for-byte comparison without overwriting files. To rebuild after intentional changes use `python3 scripts/build.py`. The [manifest](../catalog/SHA256SUMS) covers public tables, historical captures, schemas, scripts, tests, documentation, templates, license files and generated products other than itself. A changed digest indicates a changed file. It cannot certify the claims or establish who approved the file. On macOS use `shasum -a 256 -c catalog/SHA256SUMS` or on Linux `sha256sum -c catalog/SHA256SUMS`.

The optional browser test requires Playwright for Python and a local Chrome installation. The initial edition used Playwright 1.61.0. The test opens the local file offline at five viewport sizes, exercises the controls, checks exports and opens every study. For a separate environment with bundled Chromium, use the following commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install playwright==1.61.0
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/browser_check.py --channel chromium
```

### Clinical linkage

The public build verifies [screen coverage and aggregate linkage](linkage.md) offline. The snapshot preserves the first `linkage_version`, a separate `visit_version` for the Walters and FLU010 follow-up and a `measurement_version` for the [Walters reporting check](linkage.md#walters-qpcr-scale-and-zeros). The `duke_version` pins the [Duke scale and timing evidence](linkage.md#replaying-the-duke-measurement-review). None replaces the outcome appraisal. The private replays require the corresponding host collection and first source map, then the previously verified linkage folder. Check each stage into a new owner-only destination. Keep private files out of the public refresh. A new clinical key, release, interpretation or day alignment requires a new version and reconciliation.

### Focused editions

The catalog version may advance without a new search. Preserve the archived [source snapshot](../data/review/history/2026-12-23.1/snapshot.json), the [run](../data/review/history/2026-12-23.1/run.json) and the original retrieval times. Use `scripts/materials.py --from-search` only on the unchanged source edition. A separate `focus_version` identifies the [prioritization record](../data/review/history/2026-12-25.1/focus.json). See the [recount procedure](ai-screening.md#reproducing-the-checks).

Run `python3 scripts/sample_sheets.py` for live aggregate comparisons, or pass selected accessions. Check changed totals, new visits, missing group labels and series overlap before revising a preference. Keep all published and retired votes traceable. A new queue needs separate routing and evidence checks before assigning new work. The historic shortlist required both first AI readers to advance a report. The current title decisions cover the whole original queue. The shortlist sets a reading priority. It cannot overrule the ledger. Do not copy a previous routing result onto changed keys. Archive the previous prioritization and document changes in the [release history](../CHANGELOG.md).

### Preserve a full-evidence edition

The [reading history](../data/review/history/2026-12-26.6/assessments/readings.csv) captures both rounds. Keep `assessment_version` in the snapshot when reopening an assessed record. It pins this archive and prevents second-round vaccine records from returning to historical deferral. A clean checkout can replay the selection and extraction rules without any model access. The public [file index](../data/review/history/2026-12-26.6/assessments/files.csv) provides digests. Only the custodian with the private submissions and evidence can rerun the quotation and material checks. From the original release checkout, use a new staging path under `.work` for each run.

```sh
python3 scripts/collect_reviews.py .work/agent-review .work/continuation .work/recheck
python3 scripts/record_index.py .work/recheck .work/reviewer/review-2026-12-23.1/materials.csv
```

The second command refreshes PubMed citations and their capture times. Compare the results with the [released citation table](../data/review/history/2026-12-26.6/assessments/citations.csv) before promotion. Do not renumber published IDs. For a new frame, save a new source archive, retire outdated votes explicitly and carry forward the existing assignments before allocating new IDs. Keep the previously frozen frame for historical replays. Recompute the outputs, review the differences and run all checks in a separate checkout. [Reopen a record](../CONTRIBUTING.md#check-or-overturn-a-decision) to remove a current decision while retaining its history.

### Preserve the separate title check

The [audit program](../scripts/title_audit.py) checks the frozen instructions, source digests, reader orders, practice selection, flags and bootstrap estimates offline. To recheck the private reading files, the custodian can run this command with a new output filename and compare that output with the [released table](../data/review/history/2026-12-26.8/title/readings.csv). The program verifies both frozen input files, the original practice material and the two forms. It cannot reproduce an agent's judgment from a digest.

```sh
python3 scripts/title_audit.py .work/reviewer/review-2026-12-23.1/materials.csv .work/continuation/title .work/rechecked-titles.csv
```

### Audit follow-up readings

The [public replay](../scripts/recheck_report.py) uses the frozen source groups, eligibility checks and additional title readings. It checks the two assignment orders, vote dates and digests, passage numbers, all required adjudications and the conditions for releasing fields. Use the [private collector](../scripts/collect_rechecks.py) for an additional check against the saved cache, source retrievals, selected text and anonymous adjudication cases. It requires the original material and a new private destination.

```sh
python3 scripts/collect_rechecks.py .work/reviewer/review-2026-12-23.1/materials.csv .work/continuation/follow .work/rechecked-eligibility
cmp .work/rechecked-eligibility/files.csv data/review/history/2026-12-26.9/checks/files.csv
cmp .work/rechecked-eligibility/readings.csv data/review/history/2026-12-26.9/checks/readings.csv
```

The public digest cannot establish that a quotation was interpreted correctly. Preserve the earlier decisions, evidence and source assignments in any amendment. Keep the conditional analysis separate from the primary selection counts.

### Check the trial results inventory

Run `python3 scripts/registry_audit.py` to compare all 232 archived projections with ClinicalTrials.gov. The command uses ten identifiers per request, rejects missing or extra responses and reports changed records. `--out .work/trial-check.csv` saves a new dated capture with no measurement values. The [offline index](../data/review/history/2026-12-26.11/registries/index.csv) records field counts and digests. Treat later changes as a new comparison and retain the original projection. See the [result rules](../catalog/trial-results.md).

### Verify the symptom workbook

The [P0024 workbook check](../catalog/symptom-coverage.md) has a [dated source register](../data/review/history/2026-12-26.26/symptoms/verification.json). The collection and item are separate citations to one public workbook. The script checks both versions, their relationship and the terms shown in their metadata. It checks the workbook bytes before reading the grid and reports no participant labels or values.

```sh
python3 scripts/symptom_coverage.py --check
python3 scripts/symptom_coverage.py --replay
```

The first command verifies only the published summary and input list. The second reads six public metadata records and one workbook into memory. It compares the reviewed fields, checks the pinned SHA-256 digest, verifies the block layout and counts finite numeric observations. This does not verify the original data collection or the meaning of zeros. A change to an API counter can alter the response digest without changing the reviewed fields. For an exact byte comparison against the original capture, use `--cache DIRECTORY` with the seven filenames listed in the register.

If the file, terms or version changed, retain the old record. Review the changed source separately before publishing a new comparison. Keep copies of original files and API responses out of Git. The original vote files and count definitions remain fixed.

### Verify the availability review

[The follow-up](../catalog/availability.md) starts from the original 461 unresolved records. The first [plan](availability.md) covers 14 selected cases. The [later addition](additional-abstracts.md) covers four more. All commands run from the repository root.

```sh
python3 scripts/availability.py --check
python3 scripts/availability.py --repeat .work/availability-repeat
```

The first command is offline. It checks the frozen source selection against the [request register](../data/review/history/2026-12-26.27/availability/responses.csv), reconstructs decisions, validates file assignments and references, and recomputes which match patterns qualified. It cannot recover source wording, validate the original fields against a passage, or substitute for independent interpretation.

The second command reruns the 197 public bibliographic requests in a **new private directory**. It uses Europe PMC, the [PMC Cloud Service](https://pmc.ncbi.nlm.nih.gov/tools/cloud/), Crossref, DataCite and DOI handles. It does not repeat the ClinicalTrials.gov capture. Use the [trial results check](#check-the-trial-results-inventory) for that. Expect several minutes. Keep the responses outside Git.

- The dated index records the SHA-256 of each exact request URL, including the query, and the byte count and SHA-256 of each successful response. The first Europe PMC request has only a completion time. Four DOI registry responses returned 404 and have no body in the archive. Lookup failures do not demonstrate absence of an underlying report.
- A new run writes `retrievals.jsonl` with result codes or failures, timestamps and digests, plus the received replies. The code compares reduced fields, ranked candidates, public versions, file digests for the PDFs and the absence of article-body paragraphs in the XML. Dynamic metadata responses may change bytes. Reassess the record if any fields or ranks differ. Preserve successful and failed attempts separately. Do not update a frozen record in place.
- To check the original capture byte for byte, use `python3 scripts/availability.py --source DIRECTORY` with the files in the dated register. The original public archive contains the metadata and digests only. Keep these raw inputs and any excerpts private. Public visibility alone does not establish reuse permission.
- Use `python3 scripts/availability.py --repeat-source DIRECTORY` for the archived second capture. The [comparison](../catalog/availability.md#did-the-same-requests-return-the-same-evidence) reports the strict check failure for the 26 December repeat. The new ranks and original ranks remain separate. The offline check compares the recorded request digests, verifies that the second capture ran sequentially after the first, recomputes candidate selection for both and compares the recorded response hashes for selected files. The two runs made requests in different orders. Reconstructing the exact title search URLs requires the local bibliographic responses. Verifying those bytes requires the two private captures. A future run with different ranks still exits with an error.

The initial PDF check used pdftotext 26.07.0 with UTF-8, splitting at page breaks. Short extracts focused on reported assignment, observed visits and contribution. Technical details, individual information and unrelated content were omitted. Some type names and durations were masked. At most 22 ranked sentences were added to each file along with selected headings and results-table labels. Y0015 had no usable passage after selection. The public line index identifies source locations. Public metadata alone cannot reproduce private sentence selection or the generative reading process.

## 2. Capture the next search

The proposed schedule is quarterly and event-driven. Start from a passing checkout. Record the prior commit, reason for the run, protocol version, UTC date and responsible reviewer. Run all searches even when looking for changes since a given date. Indexes can add older papers or revise existing records.

```sh
mkdir -p .work
run=".work/search-$(date -u +%Y%m%dT%H%M%SZ)"
python3 scripts/refresh.py "$run"
```

The default is the [48-query strategy](../data/review/history/2026-12-26.29/search/queries.csv) including `vt1` and `vt2`. It compares against the [expanded capture](../data/review/history/2026-12-26.29/search/run.json). Use `python3 scripts/refresh.py .work/original-check --original` or `python3 scripts/recheck_searches.py --original` only to reproduce the 46-query main review. Both ledgers retain their original screening decisions.

Use a fresh destination each time. The command never edits the reviewed tables. For a planned amendment, copy the current query table to a working location, edit the copy and add `--queries .work/proposed-queries.csv` to the command. Keep stable IDs for revised queries and assign fresh IDs to new searches. Preserve retired queries in version history. Review changed purposes even when search results do not change.

| Result | Meaning and action |
| --- | --- |
| Exit 0 | Complete capture. Identifier sets, memberships and checked search definitions match. Review other evidence updates as well. |
| Exit 1 | Complete capture with differences. Inspect `changes.csv` and `strategy_changes.csv`. No file is promoted automatically. |
| Exit 2 or an exception | Incomplete, invalid or interrupted run. Inspect `run.json` if present. Correct the cause and rerun into a new directory. Never accept a partial response or interpret it as zero hits. |

The capture writes `queries.csv`, `hits.csv` and `run.json` after successful searches. The hit diff lists additions, removals and changes in query membership. The strategy diff checks new, edited or retired queries and changes in NCBI translations. Inspect the run for date, endpoint and syntax differences. Verify the `complete` flag and all expected files before review. A run can stop without a manifest if interrupted. The read-only command `python3 scripts/recheck_searches.py pm1 geo1` compares selected identifier sets without capture. Omit IDs for the full comparison.

### Recheck every search route

1. Preserve the results of all 48 routine searches above even when the capture identifies changes. Compare identifiers and query translations. The date of the preceding source frame can differ from the last successful repeat.
2. Repeat the [13 additional routes](search-validation.md) using an updated identifier crosswalk and a new private directory. The stored probes have fixed date bounds. Record any proposed extension of those bounds before running it. Keep attempt logs even when retrieval fails.
3. The two [wider PubMed searches](../catalog/reference-recovery.md) already run under the default. For an optional independent comparison with the earlier additional screen, use a separate directory. Count each identifier once. Use `python3 scripts/supplementary_search.py .work/new-follow-up --compare data/review/history/2026-12-26.19/supplemental/repeat`. A complete comparison exits 1 for changed query membership or a changed translation, including a swap at constant total. Inspect every difference in `pmids.csv` and `run.json`. An exception means the comparison is incomplete. Use `--verify` to compare existing folders offline.
4. Revisit the [external source bibliographies](reference-sources.md) and [later lists](citation-audit.md) for new editions, missing identifiers and corrected versions. Keep all three external comparisons frozen. Start with the complete [protected register](search-validation.md#how-to-measure-independent-performance) and review unrecorded aliases and linked families. A search tuned on prior misses cannot validate itself.
5. Recheck the [full publication notice index](additional-records.md) with `python3 scripts/check_bibliography.py .work/bibliography-update --collect`. Reconcile linked and unlinked notices, editorial effects, registry mentions, suspensions and corrections. This checks the frozen identifiers. New identifiers need their own dated captures.
6. [Repeat citation tracing](search-validation.md#refresh-the-citation-lists) on the locked starting set. Compare both directions and both providers. Keep single-seed papers available even if multiple links receive priority. A change to the seed rule or the underlying decisions needs a new strategy record and a new archive. Preserve the original citation results separately.

### Prepare a new review frame

A new search needs a reviewed migration. The current assignment scripts, file counts, source hashes and results describe specific historical inputs. Do not rerun those assignments in place. Archive the last queue, votes, source versions, hashes and ID register together. Reconcile each changed key to a retained, changed, withdrawn or new record. A second repository listing may be a mirror or an additional assay. Preserve the source key and the relationship, not just a count of new hits.

For new or changed records, freeze the question, eligibility rules, private evidence descriptions, public source links and reader instructions before assignment. Use distinct AI sessions and separate orderings under the [current protocol](protocol.md). Check every assigned file and vote, retain both opinions and give disagreements to a third session. Verify each extraction against a source location. A missing text, unresolved population or correction stays visible. Preserve human exceptions through the [correction workflow](../CONTRIBUTING.md#check-or-overturn-a-decision). Typed counts, linkage, source terms and any affected host collection require their own checks. Rebuild all products and compare with the prior edition before publication. A successful retrieval never publishes decisions.

### December grouping amendment

`python3 scripts/audit_search.py` reconstructs the grouped strategy from the archived first edition, verifies its change ledger and compares the two complete captures. The initial grouped capture is [archived alongside its replication](../data/review/history/2026-12-22.2/run.json). It also reproduces the [vaccination search](vaccination.md) using the [next change ledger](../data/review/history/2026-12-22.2/to-2026-12-23.1.csv). Before promoting a later edition, preserve the active run in its dated history folder. Retain complete inputs and differences for each change.

The [six edits](../data/review/history/2026-12-22.1/strategy-to-2026-12-22.2.csv) only add parentheses. In pm5 the last qualification applies to the human-volunteer phrase. In pm6 the topic filter applies to the author branch. In ct12 each name has its own qualifier. In dc2 each generic title phrase has its own influenza condition. In dc7 and dc11 the title condition applies only to the last generic description phrase. This is the broader of the two plausible readings. Compare any later change by membership, including lost records.

The [development items](../data/review/history/2026-12-22.2/development-items.csv) contain the 103 distinct PMIDs and publication years from the December AI audit's 108-row known-item list. Four IDs recur across the source lists. Verify retrieval from the archived queries and hits, independently of the old list's status labels. The list was available during query design and includes off-scope material. It is unsuitable for formal validation. All three incremental matches were published before 1990.

See the [coverage analysis](search-validation.md) for the separate supplementary replay, known-item development checks and later external comparison. The [paired replay](search-validation.md#replay-the-expanded-comparison) measures the two strategies on the same reports and keeps the original result intact. The [reporting record](search-reporting.md) tracks method gaps and outstanding peer review.

### Retrieval limits

The [search code](../scripts/recheck_searches.py) uses public metadata interfaces. The [PubMed ESearch limit](https://www.ncbi.nlm.nih.gov/sites/books/NBK25499/) permits the first 9,999 IDs. The code requests up to 9,999 PubMed IDs and 5,000 for other Entrez queries. A larger PubMed response, an offset or an incomplete page stops the capture. A failed count reconciliation, duplicate identifier, missing accession, unexpected NCBI warning or ambiguous Boolean group stops acceptance. ClinicalTrials.gov supplies the total on its first page. PRIDE can send short pages and supplies a `total_records` header for list responses. Compare every reported denominator with the initial one. [DataCite cursor paging](https://support.datacite.org/docs/pagination) uses creation order. Honor the next cursor only on the original endpoint with the original query. For a larger future search, document and test nonoverlapping date or field partitions and reconcile their union before adoption. Inspect service and indexing changes, and respect request limits. A zero-hit query remains visible. A service error is never a valid zero.

For a live recheck of the 26 December Europe PMC title and abstract route, use `python3 scripts/supplement_report.py`. The command reads all pages, verifies each retained text digest and compares the extra indexing, title and registration evidence with the saved check. A missing or changed source stops the comparison. Preserve the existing snapshot and examine the difference before drawing conclusions. The offline build replays both triage codes without sending a query.

Use the [additional bibliography checks](additional-records.md#verification-and-further-updates) for the exact request batches, archived evidence and indexed notices. Run them separately from the initial source verification. Inspect publication corrections, expressions of concern and withdrawals in all changed records before releasing any affected claims.

## 3. Check source metadata independently

Search membership alone does not reveal updated enrollment, file coverage or publication details. Run these checks separately from the offline build. Preserve the audit date and output for review. Do not redirect a live result into a reviewed source file.

```sh
mkdir -p .work
python3 scripts/audit_trials.py > .work/trial-changes.csv
python3 scripts/audit_citations.py > .work/citation-changes.csv
python3 scripts/audit_hr_vilage.py
python3 scripts/audit_metadata.py --check
python3 scripts/audit_notices.py --check
audit=".work/audit-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$audit"
python3 scripts/vaccine_links.py "$audit/vaccine_links.csv"
python3 scripts/audit_identifiers.py "$audit/pubmed-aliases.csv" --compare data/review/history/2026-12-23.1/pubmed-aliases.csv
python3 scripts/audit_versions.py "$audit/versions.json"
python3 scripts/audit_updates.py "$audit/updates.json"
python3 scripts/audit_resources.py "$audit/totals.csv"
python3 scripts/audit_reports.py "$audit/reports.json"
python3 scripts/audit_terms.py --capture "$audit/terms"
python3 scripts/audit_links.py "$audit/links.csv"
python3 scripts/audit_geo.py > .work/geo-fields.csv && diff -u data/review/geo_fields.csv .work/geo-fields.csv
python3 scripts/audit_pilot.py > .work/pilot.csv && diff -u data/review/pilot.csv .work/pilot.csv
```

- Trial and citation audits compare saved public fields and write differences. Exit 0 is agreement, 1 indicates changes and 2 indicates incomplete retrieval. Confirm each difference before editing.
- The publication check reads GEO references and registry result and derived citations for all vaccine targets, including sources without a linked report. Compare `vaccine_links.csv` with [the prior capture](../data/review/vaccine_links.csv) by database and identifier, inspecting all fields except the check date. For a proposed query run, pass `--hits` with its saved hits file. Preserve previous links when a source changes, with a dated explanation.
- The identifier check reads public PubMed summaries. Use `--compare` only for a fixed queue. Inspect every changed or shared alias before judging duplicates. For a new queue, omit `--compare` and preserve the new map with the edition. Run `python3 scripts/audit_identifiers.py PATH --verify` on that map offline, and update the edition-specific target. Exit 1 flags changes or collisions, and exit 2 flags incomplete retrieval or validation.
- The HR-VILAGE audit compares selected HR-VILAGE rows, times and mixed-exposure exclusions against the pinned revision. Check for subsequent revisions separately and document any upgrade before changing the pin and source URLs.
- The GEO audit streams public sample characteristics and saves aggregate field counts. To check one accession run `python3 scripts/audit_geo.py GSE90732`. The pilot checks the whole series denominator, four public study groups, source counts and distinct time grids. It allows up to 10⁻⁸ day of rounding in the published decimal grid. Treat a new label, unit or unmatched count as a review item.
- The versions audit compares the latest available revision with the pinned HR-VILAGE dataset, duplicate map and historical workbook revisions. A changed head calls for source review. The notice checks compare PubMed publication types and links and both directions of Crossref updates. Look up unresolved DOI responses separately. Record the publisher's determination and the affected claims before changing status.
- The resource audit checks the [article crosswalk](../data/review/report_aliases.csv) and [archive totals](../data/review/resource_totals.csv). The [report audit](../scripts/audit_reports.py) checks selected aggregate counts and wording at specified locations. A publication revision, changed section label or new repository unit can invalidate the check. Review a failed lookup and the source itself before interpreting changes. These live commands can write a proposed result even when returning a difference. Check exit status and preserve each attempt.
- The term check saves tags and source locations for manual comparison. A word match is insufficient for inclusion or extraction. The landing-page checker sends HEAD requests only to reviewed hosts, without following redirects. It returns 1 when a destination requires attention, including a refused HEAD request. Look up the public record through an authorized route and retain the original result.
- Revisit repository landing pages, rights, file versions, corrections, withdrawn reports and controlled-access routes. These checks do not establish licensing, consent, study independence or eligibility. No raw assay files are retrieved by these commands.

## 4. Review and promote

1. Inspect changed searches and validate them against known records. Include newly indexed citations, repository versions and public registry links. Investigate vanished records, merges, changes of access and withdrawals. Keep the original IDs and their history. Do not silently discard a screened item because it has disappeared from an index.
2. Establish an auditable path for withdrawn or renamed items. Preserve any previously screened key outside the latest hit set as a supplementary route in [additional.csv](../data/review/additional.csv) with a public source and explanation. Keep ClinicalTrials.gov decisions for current hits and any retained supplementary registrations under their original namespace. The archive triage table covers the latest structured archive hits. Preserve prior archive decisions in version history. If a key changes namespace, retain its relationship to the new key and review the duplicate decision.
3. Save the new definitions, hits, run, replication and differences in a dated search directory. Reconcile identifiers against both ledgers using [the current routing table](../catalog/search-screening.csv) as a guide. Move the active version and its checks together after review. Preserve the original `data/review/queries.csv`, `hits.csv` and `run.json` as inputs to the main screening history and the paired comparison. A separate main-review migration must archive those inputs and update their replay paths.
4. Update studies, source citations, preliminary triage, accessions, counts, overlap notes, visit audits and the priority worklist together. Prepare independent review sheets according to the [contributor guide](../CONTRIBUTING.md). Report all remaining work. A map may be released with pending decisions if clearly described.
5. Advance the `YYYY-MM-DD.n` edition and UTC review date in [snapshot.json](../data/review/snapshot.json), align [CITATION.cff](../CITATION.cff) and update [CHANGELOG.md](../CHANGELOG.md). Reconcile reviewer roles and human readings in the [governance record](ai-and-governance.md) and the [reporting checklist](reporting.md) with the ledger and retired votes. Record material protocol changes with rationale, affected decisions and re-review requirements. Check the public source links, review dates and version pins. Explain any change to numerical regression expectations. Never weaken an invariant to make a build pass.
6. Run the offline build and tests, the browser check if the interface changed, and the relevant live audits. Inspect the staged list and diff for unapproved data or identifiers. A second maintainer should reproduce the outputs and review the scope of the release. Publish only reviewed public material and retain a commit-specific citation. Verify the published commit from a fresh clone.

For a no-change run, record the check date, baseline, scope, outcome and next planned review. If publishing new search dates, promote the complete run and advance the edition even when the identifier sets match. Keep the last verified edition available during outages or unresolved updates.
