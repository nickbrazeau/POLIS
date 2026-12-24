# How POLIS was produced and who needs to check it

**23 December 2026 · Public evidence map** · [Protocol in effect](protocol.md) · [Selection counts](../catalog/review-progress.md) · [Review of the proposed work](plan-review.md)

Public sources, software and AI assistance were used to prepare the starting catalog. No named person has signed off on the search, eligibility decisions, claim extraction, study identity or reuse permissions in this edition. Repository ownership and authorship of a source paper do not imply endorsement.

## Work already done

| Work | Assistance and checks | What remains uncertain |
| --- | --- | --- |
| Starting map, edition 2026-12-22.1 | OpenAI ChatGPT/Codex assisted with finding sources, interpreting reports, linking records, proposing the protocol and writing software and text. Source links, version pins, aggregate checks and tests accompany the map. | The original manual discovery path is incomplete. The record labels are preliminary. |
| Critical review of the starting map | Anthropic Claude assessed source coverage, selected fields, search behavior and fault tests, and proposed seven work packages. | Its judgments and test thresholds were proposals. They were never independent reviewer decisions. |
| Amendment, edition 2026-12-22.2 | OpenAI Codex reviewed the proposals against the baseline before editing. It checked source claims, reproduced searches, drafted reviewer materials and changed software and metadata. The [amendment log](../CHANGELOG.md) and [plan assessment](plan-review.md) distinguish observed results from proposed criteria. | A second model or a second run can repeat an error. The work still requires independent human review. |
| Scope amendment, edition 2026-12-23.1 | The review owner requested one identifier system and added assigned vaccination. OpenAI Codex prepared the migration, updated queries, compared public source records and added draft claims and reviewer tools. | The expanded searches and provisional classifications need independent assessment. No AI output was accepted as a reviewer vote. |
| Proposed AI first reading, edition 2026-12-23.1 | The review owner asked whether AI could do the initial screening with a person reading the uncertain records. Anthropic Claude, working in Claude Code, proposed a [procedure](ai-screening.md), wrote the reader instructions and software and ran two Claude models over the queue. Claude agents then reviewed the design four times and twice checked the changes that followed the fourth review, and Claude corrected the faults they found. The [run record](../data/review/history/2026-12-23.1/ai-screening/run.json) gives the models, settings, exact instructions, totals, digests and each change to the routing rule. | Nothing is adopted and no record is excluded. No person has reviewed the design, the instructions or any AI answer. The blinded human reading and the stated check are pending. Both readers come from one provider. |

The retained record does not establish all model versions, settings or prompts used for the earlier work. Reproduction here means rebuilding the catalog from the published inputs and auditing the stated checks. It does not guarantee regeneration of a model's judgments. Scripts for retrieval, normalization, linking candidates and checking counts are distinct from eligibility decisions. No AI vote, screening exclusion or appraisal is admissible under protocol 1.1. The [proposed AI first reading](ai-screening.md) would let two agreeing AI readings set a record aside at the first reading, once the owner approves it and the human audit is complete. An AI answer would still not be a vote. The audit result decides whether any AI exclusion stands. A record missing from an automated search remains a potential source of selection bias.

## Vacant roles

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
