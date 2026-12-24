# Contributing to POLIS

Start with the [review protocol](docs/protocol.md), [data dictionary](docs/data-dictionary.md) and [open-data plan](docs/open-data-plan.md). Public contributions should be traceable to public records.

## Propose a correction

Identify the POLIS record, accession or report. Give a public URL and a useful location such as the table, page, figure or repository field. Explain the proposed correction, the unit being counted, any remaining ambiguity and whether it changes eligibility, reuse or overlap. When evidence conflicts, preserve both claims and explain why one is preferred.

For a new lead, start with the study family, sources and stable accession. Record related trial IDs and potential duplicates. Preserve existing POLIS IDs. Add sources to [the directory](data/sources.csv), use [additional routes](data/review/additional.csv) for public leads outside structured searches, and put new resource assignments in [releases.csv](data/releases.csv). Add an [action and acceptance check](data/collation.csv) for every public primary listing.

Do not submit identifiable information, participant or sample-level records, unpublished files, access credentials, completed access forms, licensed full text or third-party archives. Keep any restricted analysis outside the checkout. Verify that URLs contain no expiring signatures or personal tokens.

## Prepare local review material

[Protocol 1.1](docs/protocol.md) remains active. The [v2 draft](docs/protocol-v2-draft.md) records the scope decision and the work that precedes formal screening. The following commands use example codes, never assigned identities. They require Python 3.10 or newer. The first command retrieves public bibliographic metadata over the network. Use a Python installation with a current certificate store.

```sh
python3 scripts/materials.py .work/neutral.csv
python3 scripts/calibration.py prepare .work/neutral.csv .work/practice.csv
```

The first file holds public source identifiers and links, headings or titles, summaries, retrieval time, edition and missing-text reasons. Retrieval errors produce a nonzero exit **after** writing the file. Inspect the status counts. Retry incomplete lookups with `python3 scripts/materials.py .work/retry.csv --retry .work/neutral.csv` and use the final reviewed path for every subsequent command. Partial records need a manual source check. The timestamp identifies the retrieval run, not a publication date. A cached record retains its prior timestamp. The file contents can change upstream. Preserve the exact local copy and its checksum with the review team. Avoid submitting text, credentials, personal identifiers or unreviewed worksheets to GitHub. Keep licensed or sensitive materials outside the checkout under appropriate controls.

Give both reviewers separate copies of the **same** practice file. Neither the comparison nor individual files should be visible to the other reviewer before lock. Enter an assigned public code, a screen decision, any exclusion reason, any duplicate target, a precise locator and decision date for each row. Leave source links and retrieved fields intact. The tool rejects incomplete, changed or repeated records, identical reviewer codes and use of practice files as formal submissions.

```sh
python3 scripts/calibration.py compare .work/neutral.csv .work/practice-report.json .work/practice-A.csv .work/practice-B.csv
```

Keep the discrepancy list and reviewer codes local. Report the two strata separately, including undefined estimates. For a new round use the same new `--seed` for preparation and comparison. Document any repeated records. Verify actual independence outside the software.

## Screen a frozen edition

The [screening queue](catalog/screening.csv) shows current progress. The [review guide](data/review/README.md) defines each column, stage and workload. Use the [vaccination rules](docs/vaccination.md) for vaccine and mixed trials. It includes citations, registries, deposits and related records. The review lead should identify two reviewers, allocate distinct public codes and record the commit used. Run the following commands in that same checkout. Replace example codes with the assigned codes.

```sh
python3 scripts/screening.py export .work/initial-A.csv --reviewer R01 --material .work/neutral.csv
python3 scripts/screening.py export .work/initial-B.csv --reviewer R02 --material .work/neutral.csv
```

For a shared workload add `--batch 1/40` to **both** commands, then use `2/40` through `40/40` for the other pairs or sessions. Use a new output name for each worksheet. Assign every batch to two distinct people. The exporter uses the full sorted queue, so a later adjudication or a first vote cannot shift other records between batches. Keep the same edition and batch count. Worksheet preparation and prioritization cannot supply a vote.

Both link-only and augmented exports identify the edition. Use a separate file per reviewer, stage and role. An unversioned decision ledger cannot substitute for a returned worksheet. Store review drafts and proposed imports under `.work/` or in an approved location outside the checkout.

Reviewers work independently until both sets of decisions are locked. Provide each reviewer only their worksheet and the protocol. The worksheets omit existing judgments and study classifications. Public sources and the catalog itself remain accessible, so the tool alone cannot guarantee blinding.

- Preserve `database`, `identifier`, `stage`, `role` and `reviewer`. Codes must be 2–20 uppercase letters, digits, underscores or hyphens and start with a letter.
- Initial `screen` decisions are `advance` or `exclude`. Full-evidence `full` decisions are `include`, `exclude`, `unclear` or `unavailable`.
- For `exclude`, give one `reason` from the [ordered list](docs/protocol.md). For `duplicate`, specify the retained `duplicate_database` and `duplicate_identifier`. Do not chain duplicates.
- Confirm or update `source_url` to a stable, public HTTPS source. Supply `locator` with the evidence location and a short rationale. Add `decided_on` as YYYY-MM-DD. For unavailable reports record the retrieval attempt. Leave unassessed rows untouched.
- Keep public fields concise and free of personal identifiers. Use UTF-8 CSV. Preserve numeric identifiers and date precision when using spreadsheet software.

Stage completed votes locally. The merge reads the current published decision ledger and the new worksheet files. It ignores untouched rows, checks the edition for enriched sheets, strips bibliographic text and validates completed entries. It refuses to overwrite an existing output. Do not paste text into a public locator. Reviewers should use source pointers and concise original explanations.

```sh
python3 scripts/screening.py merge .work/initial-reviewed.csv .work/initial-A.csv .work/initial-B.csv
```

Check the resulting diff and public content. After review, promote the validated file to [decisions.csv](data/review/decisions.csv), update the snapshot date and version, and rebuild. Use the same edition of the updated ledger when preparing the next stage. Do not merge previously promoted votes a second time.

```sh
python3 scripts/screening.py export .work/initial-conflicts.csv --reviewer R03 --role adjudicator
python3 scripts/screening.py export .work/full-A.csv --reviewer R01 --stage full
python3 scripts/screening.py export .work/full-B.csv --reviewer R02 --stage full
```

A third reviewer can adjudicate only conflicts and must be distinct from both original reviewers. Retain original votes and the explanation for the resolution. Full worksheets contain only records advanced through the initial stage. Regenerate them for newly advanced records after adjudication. Repeat the merge and review steps for each stage. Use `--stage full --role adjudicator` for full-evidence disagreements.

If new evidence changes an existing judgment, record the reason in [the change log](CHANGELOG.md). Preserve the prior version in Git. Reopen the affected stage in a reviewed change, retire dependent decisions for that record from the active ledger, and obtain new independent decisions. Identify related records or duplicate targets that also require review.

The reopening command stages a proposed active ledger, retired votes and a dated event with a digest of the previous normalized ledger. For example, the following command would work only if that identifier had a full-stage decision.

```sh
python3 scripts/screening.py reopen .work/reopened PubMed 27094330 --stage full --reviewer R03 --reason "Newly available correction"
```

A screen reopening retires dependent full decisions. A full reopening retains valid initial screening. Reconsider any decision that cited an affected duplicate target. Inspect the three files and any related reports. Preserve the approved, sanitized history with the prior edition and document the review in the change log before replacing the active ledger.

### Proposed AI first reading

The [proposal](docs/ai-screening.md#commands) lists the commands that prepare batches for two AI readers, freeze their answers, name the planned human readers, write one blinded worksheet for each, seal the returned decisions and publish the check. Protocol 1.1 stays in force until the owner adopts the proposal and the audit is complete. Commit and push every change before the calibration round and the first worksheet. The `worksheet`, `seal` and `publish` commands start only when every file in the repository is committed, apart from the paths `.gitignore` names. The first worksheet marks the run record, and the mark fixes the samples and the readers. Run the build, commit and push after each worksheet, after the seal and after publication. Treat the worksheet like any other first-stage worksheet and keep it under `.work/`. **A reader opens nothing in the run folder.** Its answer table, sample lists, batch keys and summary counts all reveal AI answers. The `worksheet` command writes the sheet without showing any of them, and the `progress` command tells a reader only how many rows are still undecided. Each planned reader decides every row. On this sheet use `duplicate` only for the same evidence item, as the protocol defines it, and only when the record to keep is also on the sheet. Otherwise decide the record on its own text and name the other one in the locator. `seal` then fixes the decisions in the run record and counts nothing. `publish` counts the sealed decisions once and releases them with the answer table. Do not merge such a worksheet into the ledger. The ledger still follows protocol 1.1, as the proposal explains.

## Check individual claims and release links

```sh
python3 scripts/assessment.py prepare .work/fields.csv
python3 scripts/assessment.py compare .work/comparison.csv .work/fields-A.csv .work/fields-B.csv
python3 scripts/assessment.py compare .work/resolved.csv .work/fields-A.csv .work/fields-B.csv .work/fields-C.csv
```

The first command gives the inventory prompts without proposed numerical values or judgments. Issue separate copies to independent checkers. Select the applicable tasks by record, group, claim and release. The two reviewers should receive the same tasks. For new reports or arms, add traceable tasks in a reviewed revision. These prompts cannot establish eligibility or completeness.

- Keep the edition, task keys, context and hints unchanged. Cite the actual evidence and version, exact locator, assessor code, assessment date and rationale. Include a second public URL and locator for contradictory evidence. For missing evidence document the attempted retrieval and date.
- For record, group or count fields use `reported`, `unclear`, `unavailable` or `inapplicable`. Only reported values have a `value`. For a count include a whole number, `unit` of `people`, the specific `population` and `basis` of `Observed` or `Planned`. Use the source definition. Other fields use concise original text.
- For each proposed link review the six [appraisal domains](docs/protocol.md#extraction-appraisal-and-synthesis) individually. Use `supported`, `uncertain`, `conflicting` or `unavailable`. Record evidence and rationale without a numeric score.
- Compare two locked files. Preserve both originals and examine the rationales even for matching values. A third file can resolve conflicts only after the first two assessments. Matching fields and locators do not establish correctness. An unavailable or uncertain result still requires follow-up. No assessment command writes to the public catalog.

## Check a contribution

Edit the source tables, scripts or templates. Build the generated files and run the offline tests from the repository root.

```sh
python3 scripts/build.py
python3 scripts/build.py --check
python3 -m unittest discover -s tests
git diff --check
```

Review the actual diff, including generated outputs. Explain changes to study identity, population definitions, access status and the counts in the [progress report](catalog/review-progress.md). Update the version and change log for a new public edition. The [update guide](docs/update.md) describes search reruns, live audits and release checks.
