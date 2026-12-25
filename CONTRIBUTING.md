# Contributing to POLIS

Start with the [review protocol](docs/protocol.md), [data dictionary](docs/data-dictionary.md) and [open-data plan](docs/open-data-plan.md). Public contributions should be traceable to public records.

## Propose a correction

Open an [issue](https://github.com/nickbrazeau/POLIS/issues) or a pull request. Identify the POLIS record, accession or report. Give a public URL and a useful location such as the table, page, figure or repository field. Explain the proposed correction, the unit being counted, any remaining ambiguity and whether it changes eligibility, reuse or overlap. When evidence conflicts, preserve both claims and explain why one is preferred.

For a new lead, start with the study family, sources and stable accession. Record related trial IDs and potential duplicates. Preserve existing POLIS IDs. Add sources to [the directory](data/sources.csv), use [additional routes](data/review/additional.csv) for public leads outside structured searches, and put new resource assignments in [releases.csv](data/releases.csv). Add an [action and acceptance check](data/collation.csv) for every public primary listing.

Do not submit identifiable information, participant or sample-level records, unpublished files, access credentials, completed access forms, licensed full text or third-party archives. Keep any restricted analysis outside the checkout. Verify that URLs contain no expiring signatures or personal tokens.

## Prepare local review material

Use [protocol 1.2](docs/protocol.md). The [reading list](catalog/shortlist.md) assigns 13 reports. The full search queue preserves the other leads. Keep source text, drafts and working decisions in a private directory. The public repository ignores `.work/`.

```sh
umask 077
python3 scripts/materials.py --listed .work/neutral.csv
```

This fetches the public title and summary of each listed report into a local file. If any text is missing, run the command again with `--retry .work/neutral.csv` and a new file name, or follow the original source. Keep uncertainty explicit. Without `--listed` the command fetches text for the whole queue, which readers do not need. If the search is unchanged, you can pass `--from-search PATH` to reuse a complete cache from the recorded search edition. The command checks every identifier and URL before relabeling the edition. It keeps the original retrieval times.

## Screen a frozen edition

Use two distinct, consenting humans. The maintainer invites them, issues their codes and agrees a private way to return the files. `R01` and `R02` are illustrative codes. Assign each only once per round. Give each reader a separate, unmarked worksheet or offline form. Do not distribute the source cache. The form contains the selected records only. It needs a worksheet exported with `--material`.

```sh
python3 scripts/screening.py export .work/full-A.csv --reviewer R01 --material .work/neutral.csv
python3 scripts/screening.py export .work/full-B.csv --reviewer R02 --material .work/neutral.csv
python3 scripts/reading_form.py .work/full-A.csv .work/reader-A.html
python3 scripts/reading_form.py .work/full-B.csv .work/reader-B.html
```

Both AI readers advanced every listed report, so people start with the full evidence. Read the report, its supplements and the linked series or trial. Open the HTML locally in a browser. The form links those public records and lists four points to settle. It records the date on edit and requires a source location and rationale. Drafts are private to the browser profile and file when storage is available. Each download includes only completed decisions. Return the latest CSV once, using the assigned code. The merge example below calls the two returned files `returned-A.csv` and `returned-B.csv`. Never publish a private HTML file or a worksheet with abstracts.

A person assessing one record at one stage uses one reading. Each report needs two, and a third if the two people disagree. The 13 reports take 26 readings and at most 39 across the team. Count any other readings, including retired votes, in `other_reads` in [snapshot.json](data/review/snapshot.json). The software cannot count work outside the ledger unless it is recorded. Stop at 50. The original 100-record calibration exercise and large AI audit are outside this round. Resolve ambiguous rules after the first independent decisions.

Optionally split the selected reports between pairs by applying the same `--batch 1/2` to both exports and `--batch 2/2` to the other pair. Do not assign the same record twice to the same reviewer. Without a batch the reading order follows the public list.

Both link-only and augmented exports identify the edition. Use a separate file per reviewer, stage and role. An unversioned decision ledger cannot substitute for a returned worksheet. Store review drafts and proposed imports under `.work/` or in an approved location outside the checkout.

Reviewers work independently until both sets of decisions are locked. Provide each reviewer only their worksheet and the protocol. The worksheets omit existing judgments and study classifications. Public sources and the catalog itself remain accessible, so the tool alone cannot guarantee blinding.

- Preserve `database`, `identifier`, `stage`, `role` and `reviewer`. Use 2–20 uppercase letters, digits, underscores or hyphens, beginning with a letter. Codes starting with `AI` are reserved and cannot vote.
- Full-evidence `full` decisions are `include`, `exclude`, `unclear` or `unavailable`. Listed reports use only these. Initial `screen` decisions are `advance` or `exclude`. They apply to records outside the list, and nobody is assigned one in this round.
- For `exclude`, give one `reason` from the [ordered list](docs/protocol.md). For `duplicate`, specify the retained `duplicate_database` and `duplicate_identifier` as they appear in [screening.csv](catalog/screening.csv). Do not chain duplicates.
- Confirm or update `source_url` to a stable, public HTTPS source. Supply `locator` with the evidence location and a short rationale. Add `decided_on` as YYYY-MM-DD. For unavailable reports record the retrieval attempt. Leave unassessed rows untouched.
- Keep public fields concise and free of personal identifiers. Use UTF-8 CSV. Preserve numeric identifiers and date precision when using spreadsheet software.

Stage completed votes locally. The merge reads the current published decision ledger and the new worksheet files. It ignores untouched rows, checks the edition for enriched sheets, strips bibliographic text and validates completed entries. It refuses to overwrite an existing output. Do not paste text into a public locator. Reviewers should use source pointers and concise original explanations.

```sh
python3 scripts/screening.py merge .work/reviewed.csv .work/returned-A.csv .work/returned-B.csv
```

Check the resulting diff and public content. Wait until both readers have returned their files before you go on. Publishing one reader's votes would show them to the other, and a new edition number makes every older worksheet and form invalid. After review, promote the validated file to [decisions.csv](data/review/decisions.csv). Set the new version and date in the snapshot and in [CITATION.cff](CITATION.cff), add an entry to [CHANGELOG.md](CHANGELOG.md), and rebuild. The [release steps](docs/update.md#4-review-and-promote) list the remaining checks. Prepare the adjudication sheet from the updated ledger. Do not merge previously promoted votes a second time.

```sh
python3 scripts/screening.py export .work/conflicts.csv --reviewer R03 --role adjudicator
```

A third reviewer can adjudicate only conflicts and must be distinct from both original reviewers. This sheet lists the disputed reports only. The third reader can see in the public ledger how the first two voted. Return the sheet and merge it in the same way. Retain the original votes and the explanation for the resolution.

A report whose outcome is `unclear` or `unavailable` stays pending, and nobody is assigned to it. Look for the missing evidence first. Then reopen the report as described below and have two people read it again. The earlier readings still count toward the 50.

If new evidence changes an existing judgment, record the reason in [the change log](CHANGELOG.md). Preserve the prior version in Git. Reopen the affected stage in a reviewed change, retire dependent decisions for that record from the active ledger, and obtain new independent decisions. Identify related records or duplicate targets that also require review.

The reopening command stages a proposed active ledger, retired votes and a dated event with a digest of the previous normalized ledger. For example, the following command would work only if that identifier had a full-stage decision.

```sh
python3 scripts/screening.py reopen .work/reopened PubMed 26801061 --stage full --reviewer R03 --reason "Newly available correction"
```

When promoting a reopening, carry `other_reads_after_reopening` from the event into the new snapshot’s `other_reads`. A screen reopening retires dependent full decisions. A full reopening retains valid initial screening. Reconsider any decision that cited an affected duplicate target. Inspect the three files and any related reports. Check `reopen.json` and `retired.csv` for personal details, then keep both in `data/review/history/EDITION/`, where `EDITION` is the version named in `reopen.json`. Document the review in the change log and replace the active ledger.

### AI-assisted prioritization

The [method and verification commands](docs/ai-screening.md) explain the two completed readings and the limits of the resulting selection. The historical audit commands cannot issue worksheets for this edition. The CSV merge rejects votes outside the focused assignment. Verify consent, independence and cumulative workload before recording votes.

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
