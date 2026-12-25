# How POLIS was produced and who needs to check it

**25 December 2026 · Public evidence map** · [Protocol in effect](protocol.md) · [Selection counts](../catalog/review-progress.md) · [Review of the proposed work](plan-review.md)

Public sources, software and AI assistance were used to prepare the starting catalog. No named person has signed off on the search, eligibility decisions, claim extraction, study identity or reuse permissions in this edition. Repository ownership and authorship of a source paper do not imply endorsement.

## Work already done

| Work | Assistance and checks | What remains uncertain |
| --- | --- | --- |
| Starting map, edition 2026-12-22.1 | OpenAI ChatGPT/Codex assisted with finding sources, interpreting reports, linking records, proposing the protocol and writing software and text. Source links, version pins, aggregate checks and tests accompany the map. | The original manual discovery path is incomplete. The record labels are preliminary. |
| Critical review of the starting map | Anthropic Claude assessed source coverage, selected fields, search behavior and fault tests, and proposed seven work packages. | Its judgments and test thresholds were proposals. They were never independent reviewer decisions. |
| Amendment, edition 2026-12-22.2 | OpenAI Codex reviewed the proposals against the baseline before editing. It checked source claims, reproduced searches, drafted reviewer materials and changed software and metadata. The [amendment log](../CHANGELOG.md) and [plan assessment](plan-review.md) distinguish observed results from proposed criteria. | A second model or a second run can repeat an error. The work still requires independent human review. |
| Scope amendment, edition 2026-12-23.1 | The review owner requested one identifier system and added assigned vaccination. OpenAI Codex prepared the migration, updated queries, compared public source records and added draft claims and reviewer tools. | The expanded searches and provisional classifications need independent assessment. No AI output was accepted as a reviewer vote. |
| First AI reading of the 23 December queue | Claude Code prepared two model readings, revised routing safeguards and retained a [record of the run](../data/review/history/2026-12-23.1/ai-screening/run.json). | The large human audit was proposed and never started. Its numerical recall criterion has been retired. |
| Focused review, edition 2026-12-25.1 | The owner adopted AI-assisted screening, prioritized high-quality challenge evidence and limited human work to 50 readings. Claude models supplied a [second reading](../data/review/history/2026-12-25.1/focus.json). OpenAI Codex recounted the private answers, checked public metadata and reports, chose the [working preferences](ai-screening.md), prepared a first list of eight reports and tested the software. Claude Code then reviewed that work. It extended the list to 13 reports, applied the adopted rule that such reports start at full evidence, corrected the participant key for one series and repeated the checks. | The choices are retrospective. The AI readers and Claude Code come from the same provider and can share errors. No human sensitivity audit, independent study selection, risk-of-bias appraisal or sign-off has taken place. |

The retained record does not establish all model versions, settings or prompts used for the earlier work. Reproduction here means rebuilding the catalog from the published inputs and auditing the stated checks. It does not guarantee regeneration of a model's judgments. Scripts for retrieval, normalization, linking candidates and checking counts are distinct from eligibility decisions. Under [protocol 1.2](protocol.md#independent-screening) two agreeing AI readings can send a listed report straight to full evidence. They can also leave a record without an assignment in this round. Such a record stays in the queue as unreviewed. No AI answer counts as a vote, an exclusion or an appraisal. A record missing from an automated search remains a potential source of selection bias.

## Vacant roles

The repository owner chose the scope, the AI-assisted process and the reading limit. That is not a review lead's approval. Every role below is still vacant.

| Role | Required action and dated record |
| --- | --- |
| Review lead | Approve scope, document interests, agree on updates and authorize a prospective registration with the retrospective work disclosed. |
| Information specialist | Review the full strategies, translations, platform limits, amendments and evaluation design. Record recommendations and responses. |
| Two independent reviewers and a separate adjudicator | Calibrate, work separately, keep both assessments, document reasons and resolve conflicts. Record assignments and conflicts privately. |
| Extractor and independent checker | Verify each material claim at the cited location, resolve discrepancies and appraise each study–release relationship. |
| Data steward | Establish authority for each use, resolve identity and access questions, and keep any permitted participant data in an approved private environment. |
| Maintainer and release reviewer | Review search differences, corrections, withdrawals, rights and provenance. Verify a clean build, sign the release record and record any pause. |

The team should record acceptance, relevant experience, competing interests, review date and scope of responsibility before assigning a role. Publish names only with permission. A person cannot independently check their own decision. Funding and competing-interest declarations are outstanding.

For each new AI-assisted step, record the tool and version if available, date, task, inputs allowed, validation set, human checks, errors and effect on the final product. Keep restricted texts, credentials, personal information and unpublished linkage keys out of prompts and the public repository. Changes affecting decisions require a protocol amendment and prospective validation. Use the [contribution guide](../CONTRIBUTING.md) to report a correction.
