# Which population counts held up?

[Every count and decision](population-checks.csv) · [Definitions](populations.md) · [Audit instructions](../docs/source-check-instructions.md)

Two AI agents read 107 population questions with the catalog numbers withheld. No person checked their work. They compared the number of people, observation basis and whether the value was stated or added across disjoint groups. A third AI agent settled 2 disagreements. The coordinator knew the catalog when choosing the public source passages. Agreement is not a measure of accuracy.

| Check | Result |
| --- | ---: |
| Matched the catalog on the first reading | 94 |
| Different number or basis on the first reading | 1 |
| Unresolved after the first reading and any adjudication | 12 |
| Additional, unblinded questions given to both readers | 13 |
| Supported after follow-up, same population label | 9 |
| Supported for a corrected population label | 3 |
| Still unresolved | 1 |

The second pass followed the first comparison. The same two reviewers received narrower questions, additional passages or abbreviated source notes. It is a post hoc clarification. Some of the supporting material was selected with the original count in view. Keep these findings separate from the 94 initial matches.

## Which values need special treatment?

- **C019** describes the [H3N2 cohort](https://pmc.ncbi.nlm.nih.gov/articles/PMC11608262/) of 20. Its blood and nasal subsets have 19 and 17 people respectively. Their overlap is unresolved.
- **C032 and C083** separate the [65 diary participants from the 61 included in the symptomatic analysis](https://pmc.ncbi.nlm.nih.gov/articles/PMC6064178/). The 65 in the main analysis of a different report, C033, is a separate source claim.
- **C041 remains unresolved.** The [Muller abstract and methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC5465537/) give 33 and 30 for the second validation dataset. The original 33 remains visible for traceability. Exclude it from any confirmed denominator.
- **C053** covers [100 people in a pharmacokinetic analysis](https://pubmed.ncbi.nlm.nih.gov/28639229/). The full exposure count cannot be inferred from that value.
- **C068 and C069** use the [indexed article copy](https://www.academia.edu/93678956/Psychological_Stress_Cytokine_Production_and_Severity_of_Upper_Respiratory_Illness) for the enrollment and complete-data populations. The [publisher link](https://doi.org/10.1097/00006842-199903000-00009) did not supply accessible text during the check.
- **C080** refers to recruitment in the influenza cohort alone. A separate cohort in the [same report](https://pmc.ncbi.nlm.nih.gov/articles/PMC8482058/) concerns another exposure.

Read the [original population labels and locations](../data/review/history/2026-12-26.4/populations/starting.csv), [five earlier definitions](../data/review/history/2026-12-26.4/populations/before.csv), [evidence file descriptions](../data/review/history/2026-12-26.4/populations/evidence.csv) and [individual readings](../data/review/history/2026-12-26.4/populations/votes.csv) together. Source line numbers identify private packets. The [reviewed claim digests](../data/review/history/2026-12-26.4/populations/checked.csv) bind the results to these definitions and source locations. Use the public locators for the article or repository. Identical numbers across reports do not establish identical participants. Never sum the claims to obtain a population total.
