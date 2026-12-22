# Contributing to POLIS

Start with the [review protocol](docs/protocol.md), [data dictionary](docs/data-dictionary.md) and [open-data plan](docs/open-data-plan.md). Public contributions should be traceable to public records.

## Propose a correction

Identify the POLIS record, accession or report. Give a public URL and a useful location such as the table, page, figure or repository field. Explain the proposed correction, the unit being counted, any remaining ambiguity and whether it changes eligibility, reuse or overlap. When evidence conflicts, preserve both claims and explain why one is preferred.

For a new lead, start with the study family, sources and stable accession. Record related trial IDs and potential duplicates. Preserve existing POLIS IDs. Add sources to [the directory](data/sources.csv), use [additional routes](data/review/additional.csv) for public leads outside structured searches, and put new resource assignments in [releases.csv](data/releases.csv). Add an [action and acceptance check](data/collation.csv) for every public primary listing.

Do not submit identifiable information, participant or sample-level records, unpublished files, access credentials, completed access forms, licensed full text or third-party archives. Keep any restricted analysis outside the checkout. Verify that URLs contain no expiring signatures or personal tokens.

## Screen a frozen edition

The [screening queue](catalog/screening.csv) shows current progress. It includes citations, registries, deposits and related records. The review lead should identify two reviewers, allocate distinct public codes and record the commit used. Run the following commands in that same checkout. Replace example codes with the assigned codes.

```sh
python3 scripts/screening.py export .work/initial-A.csv --reviewer R01
python3 scripts/screening.py export .work/initial-B.csv --reviewer R02
```

Reviewers work independently until both sets of decisions are locked. Provide each reviewer only their worksheet and the protocol. The worksheets omit existing judgments and study classifications. Public sources and the catalog itself remain accessible, so the tool alone cannot guarantee blinding.

- Preserve `database`, `identifier`, `stage`, `role` and `reviewer`. Codes must be 2–20 uppercase letters, digits, underscores or hyphens and start with a letter.
- Initial `screen` decisions are `advance` or `exclude`. Full-evidence `full` decisions are `include`, `exclude`, `unclear` or `unavailable`.
- For `exclude`, give one `reason` from the [ordered list](docs/protocol.md). For `duplicate`, specify the retained `duplicate_database` and `duplicate_identifier`. Do not chain duplicates.
- Confirm or update `source_url` to a stable, public HTTPS source. Supply `locator` with the evidence location and a short rationale. Add `decided_on` as YYYY-MM-DD. For unavailable reports record the retrieval attempt. Leave unassessed rows untouched.
- Keep public fields concise and free of personal identifiers. Use UTF-8 CSV. Preserve numeric identifiers and date precision when using spreadsheet software.

Stage completed votes locally. The merge reads the current published decision ledger and the new worksheet files. It ignores untouched rows, validates all completed entries and refuses to overwrite an existing output.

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

## Check a contribution

Edit the source tables, scripts or templates. Build the generated files and run the offline tests from the repository root.

```sh
python3 scripts/build.py
python3 scripts/build.py --check
python3 -m unittest discover -s tests
git diff --check
```

Review the actual diff, including generated outputs. Explain changes to study identity, population definitions, access status and the counts in the [progress report](catalog/review-progress.md). Update the version and change log for a new public edition. The [update guide](docs/update.md) describes search reruns, live audits and release checks.
