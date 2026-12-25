# How the first reports were selected

**Protocol 1.2 · 25 December 2026** · [Reading list](../catalog/shortlist.md) · [Eligibility](protocol.md#eligibility-for-the-first-synthesis) · [Instructions for reviewers](../CONTRIBUTING.md#screen-a-frozen-edition)

The review owner adopted AI-assisted first screening and asked for high-quality challenge studies within a team limit of 50 human readings. The list holds 13 reports: every controlled infection entry in the catalog with an open primary dataset, and four examples of assigned vaccine trials. It favors open, clearly described series and can miss valid studies. **Sensitivity and precision are unknown.** No AI answer includes or excludes a report.

## What happened to the 3,969 records?

The [23 December search and supplementary routes](../catalog/review-progress.md) supplied the identifiers. The prioritization on 25 December used that same queue.

| Step | Records | Interpretation |
| --- | ---: | --- |
| First reading | 3,964 | Two models received text for 3,692 records with a title and summary and 272 with a title only. Five records lacked usable text. |
| Set aside for this pass | 1,965 | Both models suggested exclusion and no routing safeguard applied. No person has checked these records. They stay in the queue as unreviewed. |
| Second reading | 1,999 | 1,205 provisional advances plus 799 in the original human route, less the five without text. Two models read each record again for exposure, measurement and design. |
| Possible controlled infection and a host profile | 109 | 95 already had a catalog link. The [remaining 14](../catalog/shortlist.md#challenge-leads-without-an-existing-link) include ten reanalyses. No new qualifying series was established from these leads. |
| Human assignment | 13 | Nine controlled infection reports from the 109 and four assigned vaccine reports from a separate group of 277. Each assignment is one PMID. |

All counts above are **source records**. A report, registration, deposit, mirror and reanalysis can concern the same people. The [aggregate results](../catalog/shortlist.md#how-the-ai-readings-informed-selection) account for all five groups from the second reading. The remaining 3,956 queue records have no human assignment in this round. No record has been formally excluded on these counts.

**People start at full evidence.** The adopted rule skips a human first reading when both AI readers advance a record. Both advanced all 13 listed reports. In this round the software applies the rule to those reports only. The other provisional advances wait without an assignment.

### First reading

Claude Sonnet 5.5 and Claude Opus 5.5 received the [first instructions](ai-screening-instructions.md), with distinct instructions on how to approach uncertainty. They saw the database and the available bibliographic text. The software withheld search routes, prior judgments and catalog links. It set a record aside only when both proposed exclusion. Missing text, short summaries, known catalog links and exposure terms conflicting with a suggested wrong-exposure exclusion could prevent that routing.

The answers were combined four times as safeguards changed. The [first run record](../data/review/history/2026-12-23.1/ai-screening/run.json) preserves the instructions, model names, timings, routing changes, digests and original audit proposal. The proposal called for 1,199 records per reviewer. Its planned human audit was never run. The [earlier design and its statistical assumptions](https://github.com/nickbrazeau/POLIS/blob/e7ad08036e245a7f2eb7d6172995c02af2c3e1db/docs/ai-screening.md) are retained for provenance. This focused round retires the proposed 0.95 recall target. It cannot test that target.

One of the five records without text was [PMID 39869726](https://www.ncbi.nlm.nih.gov/books/NBK611309/), a horizon scan. It arrived as a PubMed book document, which the original journal-article parser skipped. A later check recovered its title and summary. Future retrievals handle that format. We left the historical inputs and counts unchanged.

### Second reading

Claude Sonnet 5.5 and Claude Opus 5.6 each read 80 separately ordered batches of up to 25 records. The [second instructions](ai-focus-instructions.md) distinguish a repeated host profile from repeated clinical observations. One reader was asked to recheck each response against its text. The [run record](../data/review/history/2026-12-25.1/focus.json) identifies the models, settings, inputs, agreement counts, missing fields and aggregate results.

The [grouping rules](../scripts/ai_focus.py) first defer pairs agreeing on no exposure or on a review article. The infection group accepts agreement on deliberate infection, including vaccination followed by infection. Either model can flag a host profile. A GEO or ArrayExpress dataset with a possible exposure can also trigger a check. The vaccine profile group requires agreement on vaccine exposure and no indication of a single profile visit. Unresolved signals remain separate. Five missing repetition fields for reported profiles were treated as unstated. One missing virus field was unused.

The models agreed on exposure for 1,910 of 1,999 records. Shared training, common instructions, incomplete text and a single provider allow correlated errors. Agreement does not establish accuracy. Neither model’s estimates of participants or visits supply the sample counts below.

## What made a report a priority?

The list is a **curated selection** from these leads. We set the preferences after inspecting the evidence, so they describe the checks on the chosen reports. They do not rank every eligible report.

1. **Exposure and report.** Identify a primary report and a series for a controlled influenza infection study. Keep trials that assign influenza vaccination without infection in a second group. Exclude self-selection, natural experiments and observational vaccine uptake from both groups.
2. **Open primary data.** List every controlled infection entry in the catalog with an open primary dataset. Nine reports cover them. The build stops if one of these entries drops off the list. A vaccine entry with open primary data must at least appear in reserve. Two earlier deposits of Duke data, GSE30550 and GSE52428, are marked as overlaps and not listed. [P0025](../catalog/evidence.md#P0025) has an open dataset with a possible challenge group, but its parent study is unknown, so it is not listed either.
3. **A traceable profile.** Use a documented field, or a pattern in the sample title or description, to identify the person and the visit within one series. Select the relevant group first. Require both labels for every selected row. Do not join people across studies, tissues or accessions. Repeat files and assays of one visit cannot create a follow-up.
4. **Serial coverage.** Require at least 10 distinct labels with a reference visit and at least two different later visits, representing at least 80% of usable labels in that series. The denominator includes people appearing only once. Reference and later visits use separate lists of source values. A reference value does not guarantee a pre-intervention measurement. Verify its timing against the report.
5. **Study identity.** Start with the Duke, ITS and Oxford reports, where the groups are clearest. Next come four reports with returning volunteers, mixed protocols, a registration discrepancy or a patient number that restarts in each group. Keep companion series separate. Resolve missing or changing group labels, overlap and the identity of the exposure before collation.
6. **Missing keys.** Two challenge reports have open data but no confirmed public key to people and visits. We list them without a coverage figure. Both reports describe repeated measurements, and one profiled 114 people, more than any other report on the list. A reader should look for the key.
7. **Assigned vaccine.** Four trials follow. They are examples from a much larger group, not a complete set. Two are new leads without a POLIS ID. A nasal vaccine trial stays in reserve, because its expression series has only two visits.

**One open question on vaccines.** The two new leads test an H5N1 vaccine and a chimeric vaccine. The [AI instructions](ai-screening-instructions.md) counted any influenza vaccine. The [eligibility table](protocol.md#eligibility-for-the-first-synthesis) names seasonal, multivalent and live attenuated vaccines and leaves the others open. Both reports stay on the list until the review owner decides. Settle this before anyone reads them.

A public sheet makes verification feasible. It cannot establish low risk of bias, complete follow-up, comparability across groups or permission to pool data. The [appraisal domains](protocol.md#extraction-appraisal-and-synthesis) still apply. A study with two visits or restricted data can remain eligible. Labels may identify people imperfectly, and one label can represent an episode instead of a person. Keep raw row counts, person–visit pairs, label counts and enrollment distinct.

## How the 50 readings are counted

One reading is one person assessing one report at one stage. Two people read all 13 reports independently, which takes 26 readings. A third person settles at most one disagreement per report, another 13. The maximum is **39**. Earlier attempts, reopened decisions and any separate calibration readings count against the same ceiling. Keep an explicit count of work outside the active ledger. Do not assign a reserve automatically or start another task that would exceed the ceiling.

Reviewers receive neutral source material without AI answers, priorities, other reviewers’ decisions or selection notes. The private form links the public series and trial for each report. The public list is visible, so prior exposure should be disclosed. The [decision ledger](../data/review/decisions.csv) accepts independent human votes only. One vote never propagates to a linked accession, a similar report or another study arm.

## Reproducing the checks

A clean clone can rebuild the list, match its citations and verify the budget, group arithmetic and saved counts offline. A live sample check requests public metadata only. It prints aggregate counts and reports drift without rewriting the tables.

```sh
make verify-edition
python3 scripts/sample_sheets.py
```

Only a custodian with the original private source text and model responses can rerun the second count. The command checks source keys, batch membership, text, paired answers, the unlinked challenge set and the group of each selected report. It also confirms that both first readers advanced each one. It compares the resulting digests and counts with the public record. It makes no model requests.

```sh
python3 scripts/ai_focus.py .work/reviewer/review-2026-12-23.1/materials.csv \
  .work/ai-screen/run-1/ledger.csv .work/ai-screen/focus-1
```

The [sample sheet rules](../data/review/sample_sheets.csv), [report choices](../data/review/shortlist.csv) and [unlinked leads](../data/review/challenge_leads.csv) are editable evidence. The [generated CSV](../catalog/shortlist.csv) joins these choices to review status and public URLs. Keep source abstracts, model answers, participant labels, private forms and working votes outside version control. New model runs may differ.
