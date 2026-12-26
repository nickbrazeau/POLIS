# How POLIS was produced and who has checked it

**26 December 2026 · Public evidence map** · [Protocol in effect](protocol.md) · [Selection counts](../catalog/review-progress.md) · [Review of the proposed work](plan-review.md)

**AI agents searched, screened, extracted and wrote this edition. They also act as its reviewers.** The review owner asked for this on 25 December 2026. No named person has checked or signed off on the search, eligibility decisions, claim extraction, study identity or reuse permissions. Repository ownership and authorship of a source paper do not imply endorsement.

## Work already done

| Work | Assistance and checks | What remains uncertain |
| --- | --- | --- |
| Starting map, edition 2026-12-22.1 | OpenAI ChatGPT/Codex assisted with finding sources, interpreting reports, linking records, proposing the protocol and writing software and text. Source links, version pins, aggregate checks and tests accompany the map. | The original manual discovery path is incomplete. The record labels are preliminary. |
| Critical review of the starting map | Anthropic Claude assessed source coverage, selected fields, search behavior and fault tests, and proposed seven work packages. | Its judgments and test thresholds were proposals. They were never independent reviewer decisions. |
| Amendment, edition 2026-12-22.2 | OpenAI Codex reviewed the proposals against the baseline before editing. It checked source claims, reproduced searches, drafted reviewer materials and changed software and metadata. The [amendment log](../CHANGELOG.md) and [plan assessment](plan-review.md) distinguish observed results from proposed criteria. | A second model or a second run can repeat an error. The work still requires independent human review. |
| Scope amendment, edition 2026-12-23.1 | The review owner requested one identifier system and added assigned vaccination. OpenAI Codex prepared the migration, updated queries, compared public source records and added draft claims and reviewer tools. | The expanded searches and provisional classifications need independent assessment. No AI output was accepted as a reviewer vote. |
| First AI reading of the 23 December queue | Claude Code prepared two model readings, revised routing safeguards and retained a [record of the run](../data/review/history/2026-12-23.1/ai-screening/run.json). | The large human audit was proposed and never started. Its numerical recall criterion has been retired. |
| Focused review, edition 2026-12-25.1 | The owner adopted AI-assisted screening, prioritized high-quality challenge evidence and limited human work to 50 readings. Claude models supplied a [second reading](../data/review/history/2026-12-25.1/focus.json). OpenAI Codex recounted the private answers, checked public metadata and reports, chose the [working preferences](ai-screening.md), prepared a first list of eight reports and tested the software. Claude Code then reviewed that work. It extended the list to 13 reports, applied the adopted rule that such reports start at full evidence, corrected the participant key for one series and repeated the checks. | The choices are retrospective. The AI readers and Claude Code come from the same provider and can share errors. No human sensitivity audit, independent study selection, risk-of-bias appraisal or sign-off has taken place. |
| AI reviewers, from edition 2026-12-25.2 | The owner decided: “Have agents act as the reviewers.” Claude Code wrote [protocol 1.3](protocol.md), the [instructions](agent-review-instructions.md) and the checking software, and settled which vaccines count. The [reviewer list](../data/review/reviewers.csv) names every agent. The two readings of titles and summaries became the first stage of the review. | The first stage was adopted after its answers were known. The same system wrote the rules, runs the agents and reports the results. The initial reviewers came from one provider. No person has checked a decision. |

**Continuation on 26 December.** OpenAI Codex took over after the first two Anthropic readers stopped partway through the full-evidence review. Codex agents read assigned files in separate contexts and another agent adjudicated. The [findings](../catalog/review-findings.md) include the second round of vaccine records. The [structured readings](../data/review/history/2026-12-26.6/assessments/readings.csv) distinguish opinions on eligibility from fact checks. The [continuation rules](review-continuation.md) distinguish retained, missing and invalid submissions. No model instance serves as two voters on a record. Shared training, source gaps and shared instructions can still correlate errors.

**Source checks on 26 December.** The [separate reader register](../data/review/history/2026-12-26.5/appraisals/reviewers.csv) covers AI-C1 and AI-C2 for the population questions and AI-A1 and AI-A2 for the record, group and release checks. AI-C3 and AI-A3 saw only disagreements in their assignments. Each role used a separate Codex session with persistent reasoning. Reviewers could see the assigned sources but no preliminary verdicts in the first round. Thirteen count checks subsequently received narrower questions or additional evidence after comparison against the catalog. See [population checks](../catalog/population-checks.md) and [release appraisals](../catalog/appraisals.md). No human source review took place.

**Title audit on 26 December.** AI-S1 and AI-S2 used separate OpenAI Codex sessions with the [archived assignments](../data/review/history/2026-12-26.5/title-audit-plan.json). Both completed all 3,969. The [findings](../catalog/title-audit.md) include the original practice sample. These readings check a retrospective screen and confer no eligibility votes.

**Eligibility checks on 26 December.** AI-F1 and AI-F2 each read 109 masked files in separate OpenAI Codex sessions. AI-F3 adjudicated all seven differences using the same material and anonymous opinions. The [agent register](../data/review/history/2026-12-26.9/checks/reviewers.csv) lists the roles and model. The [post hoc analysis](../catalog/rechecks.md) is a check on the original judgments. Shared evidence and the same model can produce shared errors. No one has independently certified the results.

**Later source groups.** AI-B1 and AI-B2 checked the two later vaccine report groups in separate sessions. AI-B3 resolved their difference about participant overlap. See their [register](../data/review/history/2026-12-26.10/host-links/reviewers.csv), [coded findings](../catalog/host-fields.csv) and [sample-level criteria](host-source-check.md). The source comparison is retrospective. It does not establish permission for data use.

The retained record does not establish all model versions, settings or prompts used for the earlier work. Reproduction here means rebuilding the catalog from the published inputs and auditing the stated checks. It does not guarantee regeneration of a model's judgments. Scripts for retrieval, normalization, linking candidates and checking counts are distinct from eligibility decisions. A record missing from an automated search remains a potential source of selection bias.

Eight further Codex sessions, AI-Q1 through AI-Q8, gave two readings to each of 760 bounded files. AI-Q9 read 80 files with differences before reviewing anonymous answers. The [additional confirmation](../catalog/confirmation.md) covers all 754 earlier retained records and six diagnostic cases. The [register](../data/review/history/2026-12-26.12/confirmation/reviewers.csv) identifies each session's block. Shared models, prior selection and limited passages constrain this check.

AI-N1 and AI-N2 each assessed 418 [population records](denominator-review.md) without the earlier numbers or one another’s responses. AI-N3 resolved 41 cases after reading the evidence. The [count audit](../catalog/denominator-checks.md) distinguishes agreement on a group from agreement on an actual denominator. All three sessions used OpenAI Codex. An additional Codex reviewer checked the published outputs at `5596980`. The [resulting release restriction](count-scope.md) separates agreement on numbers from the scope of the underlying group. It changes no votes.

## Who does what

The repository owner chose the scope, the AI-assisted process and the AI reviewers. That is not a scientific approval of the results. Agents fill the working roles. Nobody fills the roles that need a person.

| Role | Now |
| --- | --- |
| Two independent reviewers and a third | [AI agents](../data/review/reviewers.csv). Every vote is on record. |
| Extractor and checker | AI agents. |
| Maintainer and release check | Claude Code and OpenAI Codex, with tests, checksums and a dated [change log](../CHANGELOG.md). |
| Review lead | **Vacant.** A person has to approve the scope, declare interests and take responsibility for the conclusions. |
| Information specialist | **Vacant.** A person has to review the search strategies and their limits. |
| Data steward | **Vacant.** A person has to settle permissions with custodians and keep any restricted data in an approved environment. |

Names are published only with permission. Funding and competing-interest declarations are outstanding.

For each new AI-assisted step, record the tool and version if available, date, task, inputs allowed, validation set, human checks, errors and effect on the final product. Keep restricted texts, credentials, personal information and unpublished linkage keys out of prompts and the public repository. Changes affecting decisions require a protocol amendment and prospective validation. Use the [contribution guide](../CONTRIBUTING.md) to report a correction.
