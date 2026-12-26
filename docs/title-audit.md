# Independent check of the title decisions

**26 December 2026** · [Review protocol](protocol.md) · [First reading](ai-screening.md) · [Original practice design](protocol-v2-draft.md)

The formal title decisions preceded this check. Their authors used the same provider for all four seats. A separate pair of agents will read the frozen titles and summaries to check for missed leads and measure consistency. This is a retrospective diagnostic. It cannot provide a human reference standard, replace a formal decision or estimate the sensitivity of the search.

## Assignment fixed before the check

1. Use the full set of 3,969 original database identifiers, including the five initially missing texts. Use the material captured on 23 December. Do not fill in later metadata. Verify that the first 100 assignments reproduce the private practice set prepared on 23 December using the [saved selection procedure](../scripts/calibration.py). Fifty were sampled from the frame and fifty from enriched groups without replacement. Neither the group nor the earlier votes appear on the form.
2. Give AI-S1 and AI-S2 identical text without search routes, identifier columns, study links, selection groups, earlier findings or access to one another. Source text can itself contain identifiers. Use separate Codex sessions and assign the remaining records in different reproducible orders. Treat all of the supplied content as evidence only. Read every assignment. Never infer a code by script, count an unreturned answer or supply a vote on the other reader's behalf.
3. For each title and summary, choose one code from the table in order. Record where the deciding information occurs. Keep study plans, possible human arms and insufficient information for further consideration. An eligible trial may assign influenza vaccination without controlled infection. Set aside observational vaccination, natural exposure alone and natural experiments. A human participant's history of receiving a vaccine alone is insufficient. No assessment of procedures, effects, individual responses or clinical suitability is sought.
4. Report raw counts including all uncertainty. In the two practice strata separately, compare advancing for any reason with exclusion. Report the four cells, positive and negative agreement, overall agreement and Cohen's kappa with 2,000 paired record resamples using the frozen seed. Show undefined draws. An undefined point estimate stays blank. Suppress an interval when over 5% of draws are undefined. A kappa below 0.70 is a flag to examine discrepancies, without changing eligibility or pooling the strata.
5. Inspect every original title exclusion for which either new reviewer sees a plausible eligible study. Show the records where only uncertainty remains separately. Preserve pass-through to full review for all 1,488 originally advanced records irrespective of this audit. Separate follow-up evidence can support an amendment. The frozen title table and both original full-evidence rounds remain intact.

## Reader codes

Choose the first applicable reason for exclusion only when the available text supports it affirmatively. If a study contains several arms, consider any potentially eligible human group. The word challenge alone, missing abstracts, age, language, lack of a data deposit and absence of an explicit baseline do not justify exclusion.

| Code | How to classify the record |
| --- | --- |
| N | Nonhuman, laboratory-only or simulation evidence without eligible human participants. A test of material from human study participants can qualify. |
| E | No study-assigned influenza exposure. Examples include natural infection alone, a self-selected vaccination, surveillance, routine care or comparisons by previous vaccination. |
| I | Different disease or exposure outside the specified influenza scope. Controlled infection must be seasonal human influenza A or an unspecified potentially eligible type. Any trial-assigned influenza vaccine is in scope. |
| L | Affirmative evidence of only a single observation, no host response or serial virology alone. A missing measurement schedule is insufficient for this exclusion. |
| R | Review, commentary, guideline or other source clearly without primary, registration, data or companion evidence. |
| P | A plausible primary report, registration, companion or public resource with an eligible exposure and possible repeated host responses in a human study. A baseline and one later measurement count, as do multiple post-exposure observations. A registry need not have results to advance at this stage. |
| U | Unsure because the available text is missing, ambiguous or insufficient. |

For the locator use T for title, S for summary, B for both and X for no text. Choose UX only for an absent title and summary. Keep all private source wording out of the response. Use the same definitions throughout. No eligibility verdict comes from this practice exercise.

In the full-frame comparison, retain potential leads whenever either reader chose P. Keep uncertainty where either chose U and neither chose P. Other pairs support exclusion at this check, even if the readers differ on its basis. Publish the original and new judgments side by side. Shared methods, sources and training can yield the same mistake. Record counts do not count distinct trials or people.
