# Contributing to POLIS

Start with the [review protocol](docs/protocol.md), [data dictionary](docs/data-dictionary.md) and [open-data plan](docs/open-data-plan.md). Public contributions should be traceable to public records.

## Propose a correction

Open an [issue](https://github.com/nickbrazeau/POLIS/issues) or a pull request. Identify the POLIS record, accession or report. Give a public URL and a useful location such as the table, page, figure or repository field. Explain the proposed correction, the unit being counted, any remaining ambiguity and whether it changes eligibility, reuse or overlap. When evidence conflicts, preserve both claims and explain why one is preferred.

For a new lead, start with the study family, sources and stable accession. Record related trial IDs and potential duplicates. Preserve existing POLIS IDs. Add sources to [the directory](data/sources.csv), use [additional routes](data/review/additional.csv) for public leads outside structured searches, and put new resource assignments in [releases.csv](data/releases.csv). Add an [action and acceptance check](data/collation.csv) for every public primary listing.

Do not submit identifiable information, participant or sample-level records, unpublished files, access credentials, completed access forms, licensed full text or third-party archives. Keep any restricted analysis outside the checkout. Verify that URLs contain no expiring signatures or personal tokens.

## Check or overturn a decision

AI agents made the review decisions under [protocol 1.3](docs/protocol.md#independent-screening). No person has checked them, so a second look is welcome. [screening.csv](catalog/screening.csv) gives the decision for every record. The [vote ledger](data/review/decisions.csv) names the agent, the reason and the place in the source. Report an error through an issue as described above.

**To replace a decision,** first retire the agents’ votes. The command writes the remaining votes, the retired votes and a dated event into a new local folder. It changes nothing public.

```sh
python3 scripts/screening.py reopen .work/reopened PubMed 26801061 --stage full --reviewer R03 --reason "Newly available correction"
```

Promote `decisions.csv` from that folder, keep `reopen.json` and `retired.csv` in `data/review/history/EDITION/`, where `EDITION` is the version named in `reopen.json`, and rebuild. The record is open again. Two people then read it separately. Give each a code that does not start with `AI` and that names nobody.

```sh
umask 077
python3 scripts/materials.py --open .work/neutral.csv
python3 scripts/screening.py export .work/full-A.csv --reviewer R01 --material .work/neutral.csv
python3 scripts/reading_form.py .work/full-A.csv .work/reader-A.html
python3 scripts/screening.py merge .work/reviewed.csv .work/returned-A.csv .work/returned-B.csv
```

The form opens in a browser, works offline and returns only completed decisions. The merge checks the returned files against the current ledger and refuses to overwrite a file. If the two people disagree, export a sheet with `--role adjudicator` for a third.

- Full-evidence decisions are `include`, `exclude`, `unclear` or `unavailable`. An exclusion needs one `reason` from the [ordered list](docs/protocol.md#independent-screening). For `duplicate`, give the other record as it appears in [screening.csv](catalog/screening.csv).
- Give a public HTTPS source, a precise `locator` and the date as YYYY-MM-DD. Do not copy source text into a public field.
- Two people can also bring back a record that the agents excluded on its title and summary. Both vote `advance` at the `screen` stage.
- The review owner allows people 50 readings in all. Count readings outside the ledger, including retired ones, in `other_reads` in [snapshot.json](data/review/snapshot.json).

Keep source text, drafts and forms under `.work/`, which Git ignores. Never publish a form or a worksheet with abstracts.

## Run the AI reviewers

The [update guide](docs/update.md) gives the full sequence. [evidence.py](scripts/evidence.py) collects one local file per record. [agent_review.py](scripts/agent_review.py) assigns batches, checks every answer against the evidence and settles the votes. Agents work from [frozen instructions](docs/agent-review-instructions.md). Add a new entry to [reviewers.csv](data/review/reviewers.csv) for a new model, provider or instruction text. Never reuse a code.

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
