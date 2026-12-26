# How AI agents read titles and summaries, and how the first 13 reports were chosen

**Protocol 1.4 · 26 December 2026** · [The 13 reports](../catalog/shortlist.md) · [Eligibility](protocol.md#eligibility-for-the-first-synthesis) · [Answers for every record](../data/review/title_screen.csv)

Two pairs of AI agents read the titles and summaries from the 23 December search on 24 and 25 December UTC. At first their answers only set priorities for people. Under [protocol 1.4](protocol.md#independent-screening) they are the first stage of the review. **Nobody has checked them. Sensitivity and precision are unknown.**

## What happened to the 3,969 records?

| Step | Records | Result |
| --- | ---: | --- |
| First reading | 3,964 | Two models read 3,692 records with a title and summary and 272 with a title only. Five records had no usable text. |
| Excluded in the first reading | 1,965 | Both models excluded the record and no safeguard applied. |
| Second reading | 1,999 | Two models read every other record again for exposure, measurement and design. |
| Excluded in the second reading | 516 | Both models found no exposure given by a study (493), or both called the record a review (23). |
| Advanced | 1,488 | 461 on controlled infection, 868 on assigned vaccines, 154 with an unclear exposure and 5 without text. |

All counts are **source records**. A report, registration, deposit, mirror and reanalysis can concern the same people. Of the 868 vaccine records, 591 appeared to mention only conventional outcomes. They received two separate readings in the [second round](review-extension.md). The [full review](../catalog/review-findings.md) uses evidence beyond the title whenever available.

### First reading

Claude Sonnet 5.5 and Claude Opus 5.5 received the [first instructions](ai-screening-instructions.md), with distinct instructions on how to approach uncertainty. They saw the database and the available bibliographic text. The software withheld search routes, prior judgments and catalog links. It set a record aside only when both proposed exclusion. Missing text, short summaries, known catalog links and exposure terms conflicting with a suggested wrong-exposure exclusion could prevent that routing.

The answers were combined four times as safeguards changed. The [first run record](../data/review/history/2026-12-23.1/ai-screening/run.json) preserves the instructions, model names, timings, routing changes, digests and original audit proposal. The proposal called for people to read 1,199 records each. That audit was never run. The [earlier design and its statistical assumptions](https://github.com/nickbrazeau/POLIS/blob/e7ad08036e245a7f2eb7d6172995c02af2c3e1db/docs/ai-screening.md) are retained for provenance. The proposed 0.95 recall target has been retired. Nothing here can test it.

One of the five records without text was [PMID 39869726](https://www.ncbi.nlm.nih.gov/books/NBK611309/), a horizon scan. It arrived as a PubMed book document, which the original journal-article parser skipped. A later check recovered its title and summary. Future retrievals handle that format. We left the historical inputs and counts unchanged.

### Second reading

Claude Sonnet 5.5 and Claude Opus 5.6 each read 80 separately ordered batches of up to 25 records. The [second instructions](ai-focus-instructions.md) distinguish a repeated host profile from repeated clinical observations. One reader was asked to recheck each response against its text. The [run record](../data/review/history/2026-12-25.1/focus.json) identifies the models, settings, inputs, agreement counts, missing fields and aggregate results.

The [grouping rules](../scripts/ai_focus.py) first defer pairs agreeing on no exposure or on a review article. The infection group accepts agreement on deliberate infection, including vaccination followed by infection. Either model can flag a host profile. A GEO or ArrayExpress dataset with a possible exposure can also trigger a check. The vaccine profile group requires agreement on vaccine exposure and no indication of a single profile visit. Unresolved signals remain separate. Five missing repetition fields for reported profiles were treated as unstated. One missing virus field was unused.

The models agreed on exposure for 1,910 of 1,999 records. Shared training, common instructions, incomplete text and a single provider allow correlated errors. Agreement does not establish accuracy. Neither model’s estimates of participants or visits supply the sample counts below.

## Independent check after the title screen

Two separate Codex agents re-read all 3,969 original title files with the [new instructions](title-audit.md). The first 100 reproduced the frozen practice materials with 50 randomly selected and 50 enriched cases. Neither reader saw the previous decisions. [Agreement and differences](../catalog/title-audit.md) are reported separately by sample. These AI judgments have no human reference standard. The [flag list](../catalog/title-flags.csv) includes seven plausible and 78 uncertain cases among the original exclusions. Nine records that both new readers would have excluded were included in the full-evidence review. These signals cannot change the formal votes on their own.

The [separate follow-up](../catalog/rechecks.md) covers all 85 flagged exclusions as well as the union of nine reverse disagreements and 16 withheld extractions. The [results](../catalog/rechecks.csv) keep the original and subsequent assessments side by side. Only eligible active records with released fields and no contrary or unresolved follow-up enter the [filtered table](../catalog/retained-records.csv).

## How were the 13 reports chosen?

The list is a **curated selection** from these leads. We set the preferences after inspecting the evidence, so they describe the checks on the chosen reports. They do not rank every eligible report.

1. **Exposure and report.** Identify a primary report and a series for a controlled influenza infection study. Keep trials that assign influenza vaccination without infection in a second group. Exclude self-selection, natural experiments and observational vaccine uptake from both groups.
2. **Open primary data.** List every controlled infection entry in the catalog with an open primary dataset. Nine reports cover them. The build stops if one of these entries drops off the list. A vaccine entry with open primary data must at least appear in reserve. Two earlier deposits of Duke data, GSE30550 and GSE52428, are marked as overlaps and not listed. [P0025](../catalog/evidence.md#P0025) has an open dataset with a possible challenge group, but its parent study is unknown, so it is not listed either.
3. **A traceable profile.** Use a documented field, or a pattern in the sample title or description, to identify the person and the visit within one series. Select the relevant group first. Require both labels for every selected row. Do not join people across studies, tissues or accessions. Repeat files and assays of one visit cannot create a follow-up.
4. **Serial coverage.** Require at least 10 distinct labels with a reference visit and at least two different later visits, representing at least 80% of usable labels in that series. The denominator includes people appearing only once. Reference and later visits use separate lists of source values. A reference value does not guarantee a pre-intervention measurement. Verify its timing against the report.
5. **Study identity.** Start with the Duke, ITS and Oxford reports, where the groups are clearest. Next come four reports with returning volunteers, mixed protocols, a registration discrepancy or a patient number that restarts in each group. Keep companion series separate. Resolve missing or changing group labels, overlap and the identity of the exposure before collation.
6. **Missing keys.** Two challenge reports have open data but no confirmed public key to people and visits. We list them without a coverage figure. Both reports describe repeated measurements, and one profiled 114 people, more than any other report on the list. A later check should look for the key.
7. **Assigned vaccine.** Four trials follow. They are examples from a much larger group, not a complete set. The two that originally lacked IDs now have [P0101 and P0102](../catalog/review-findings.md#P0101) for their linked reports, trials and series. A nasal vaccine trial stays in reserve, because its expression series has only two visits.

**Other influenza vaccines count.** The two additional reports concern an H5N1 vaccine and a chimeric vaccine. Protocol 1.2 left open whether such vaccines qualify. Protocol 1.4 includes any influenza vaccine that a study gives, labeled by type.

A public sheet makes verification feasible. It cannot establish low risk of bias, complete follow-up, comparability across groups or permission to pool data. The [appraisal domains](protocol.md#extraction-appraisal-and-synthesis) still apply. A study with two visits or restricted data can remain eligible. Labels may identify people imperfectly, and one label can represent an episode instead of a person. Keep raw row counts, person–visit pairs, label counts and enrollment distinct.

## Reproducing the checks

A clean clone can rebuild the list, match its citations, derive every title-stage outcome from the four published answers and verify the saved counts offline. A live sample check requests public metadata only. It prints aggregate counts and reports drift without rewriting the tables.

```sh
make verify-edition
python3 scripts/sample_sheets.py
```

Only a custodian with the original private source text and model responses can rerun the second count. The command checks source keys, batch membership, text, paired answers, the unlinked challenge set and the group of each selected report. It also confirms that both first readers advanced each one. It compares the resulting digests and counts with the public record. It makes no model requests.

```sh
python3 scripts/ai_focus.py .work/reviewer/review-2026-12-23.1/materials.csv \
  .work/ai-screen/run-1/ledger.csv .work/ai-screen/focus-1
```

The [sample sheet rules](../data/review/sample_sheets.csv), [report choices](../data/review/shortlist.csv) and [unlinked leads](../data/review/challenge_leads.csv) are editable evidence. The [generated CSV](../catalog/shortlist.csv) joins these choices to review status and public URLs. Source abstracts, model notes and participant labels stay outside version control. New model runs may differ.
