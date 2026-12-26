# Assigned influenza vaccination in POLIS

**Amendment to protocol 1.1 · 23 December 2026** · [Protocol](protocol.md) · [Review status](../catalog/review-progress.md) · [Earlier protocol](https://github.com/nickbrazeau/POLIS/blob/406bf3f863dfcdd108560fbd5dbee00c0628411b/docs/protocol.md)

The review owner expanded the exposure criterion after the initial evidence map and before formal screening. **Trial-assigned influenza vaccination can itself be the challenge.** The same participants must have a host response measured at two or more visits, with at least one after the assigned vaccination. The previous infection pathway continues. The recorded changes describe preliminary curation. No independent vote was carried over or inferred.

## How to apply the amendment

| Evidence | Action |
| --- | --- |
| A trial assigns influenza vaccination and measures a host response in at least some of the same people across visits | Assess the vaccine response. A baseline and follow-up or two post-vaccination visits can qualify. Randomization and a separate placebo arm are optional. |
| A trial assigns vaccination and later uses a controlled influenza infection challenge | Mark the sequence. Check the vaccine period and the infection period separately. Keep linked controls, visits and reuse explicit. Avoid counting one participant as two people. |
| Seasonal, multivalent or live attenuated influenza vaccination | Apply the assignment and repeated-measurement rules. Wild-type and H1N1 or H3N2 restrictions concern the controlled infection pathway. A vaccine descriptor is not evidence of wild-type infection. |
| A mixed trial also follows naturally occurring infections or includes a different intervention | Exclude the natural-exposure comparison. Assess a clearly separable assigned vaccine phase only if its own repeated host outcomes are reported. Record uncertainty where phases cannot be distinguished. |
| Routine vaccination, self-selection, policy or supply changes, a natural experiment or an observational comparison | Exclude under `wrong_exposure` even if there are repeated measurements. [ARIVA](https://clinicaltrials.gov/study/NCT04059991) reports an observational design. |
| Vaccine uptake or infection incidence only, a single visit, repeat assays of one specimen or unrelated people sampled at different visits | No qualifying longitudinal host response. Use the [ordered reasons](protocol.md#independent-screening) after confirming the study design. |
| Planned visits only or uncertain assignment | Look for observed results and linked reports. Keep unresolved records visible. A registration alone is insufficient to establish completed longitudinal observations. |

**Three separate questions** matter for each report. Did the trial assign vaccination? Does evidence show actual repeat host observations? Can the relevant records be identified and used in the available files? The third question governs collation. Eligibility does not require an open download.

## Four documented records

These are examples selected during the amendment. Formal eligibility and complete vaccine coverage remain open. The [evidence table](../data/review/vaccine_evidence.csv) records separate assignment and outcome locators and the main unresolved question for each.

| POLIS record | Evidence | What requires a check |
| --- | --- | --- |
| [P0097 · Cao](../catalog/evidence.md#P0097) | [Study report](https://pmc.ncbi.nlm.nih.gov/articles/PMC4092249/) describes 40 initial assignments with exceptions to randomization, 37 children analyzed and 34 with antibody measurements. | [GSE52005](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE52005) describes 37 as randomized. Its design mentions 136 analyzed samples while the listing contains 140. Reconcile both discrepancies. |
| [P0098 · Nakaya](../catalog/evidence.md#P0098) | The [report](https://pmc.ncbi.nlm.nih.gov/articles/PMC4763735/) identifies 90 randomized children in Figure 1A and paired gene expression comparisons in Figure 3A. [GSE74975](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE74975) documents randomized groups and a staggered visit schedule. | There are 230 sample records and 82 distinct subject labels. Five time labels across the series do not establish five visits for every child. |
| [P0099 · Thwaites](../catalog/evidence.md#P0099) | [NCT04110366](https://clinicaltrials.gov/study/NCT04110366) is interventional and nonrandomized. [Figure 4](https://pmc.ncbi.nlm.nih.gov/articles/PMC10697962/#Fig4) reports antibody measurements at both visits for 40 participants. | Keep 48 registered participants separate from 40 in the reported vaccine group. [GSE230494](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE230494) has 60 sample records and two time labels. Structured fields alone do not establish the pairs. |
| [P0100 · Eiden](../catalog/evidence.md#P0100) | [NCT03999554 results](https://clinicaltrials.gov/study/NCT03999554?tab=results) and the [study report](https://academic.oup.com/jid/article/227/1/103/6807529) describe within-person antibody changes. | Of 206 randomized, 185 were evaluable under the report’s definition. Check each endpoint separately. [P0043](../catalog/evidence.md#P0043) is a different trial with controlled infection. |

[P0013](../catalog/evidence.md#P0013) illustrates vaccination followed by controlled infection. [P0073](../catalog/evidence.md#P0073) remains a protocol lead pending observed results. In [P0092](../catalog/evidence.md#P0092), the vaccination and infection groups have separate denominators. Verify assignment and longitudinal outcomes in the older report.

## Search and reassessment

On 23 December, POLIS reran the 42 previous strategies and four new searches with no publication date limit on the four additions. Preflight counts and repeated captures are excluded from the totals. The [first complete run](../data/review/history/2026-12-23.1/run.json) and [replication](../data/review/history/2026-12-23.1/replication.json) agreed on all 46 query and identifier digests. The [exact strategies](../data/review/queries.csv), [changes](../data/review/history/2026-12-22.2/strategy-to-2026-12-23.1.csv) and [identifier differences](../data/review/history/2026-12-22.2/to-2026-12-23.1.csv) are saved.

| Query | Source and approach | Matches before deduplication |
| --- | --- | ---: |
| `vp1` | PubMed, trial and timing language with influenza and vaccination in the title | 165 |
| `vp2` | PubMed, host profiling and human population terms with influenza and vaccination in the title | 178 |
| `vg1` | GEO human series with influenza and vaccine terms | 230 |
| `vc1` | ClinicalTrials.gov, interventional study type with vaccine and influenza title terms and longitudinal or profiling terms | 149 |

The four additions matched 718 distinct source keys, of which 500 were new. The former strategies also retrieved one newly indexed or newly matched PubMed record. The [hit ledger](../data/review/hits.csv) preserves all query memberships. The former queue of 3,289 gained 501 search identifiers and 179 additional PubMed identifiers via source links. The [current queue](../catalog/screening.csv) therefore contains 3,969 source records.

The [reassessment list](../data/review/reassessment.csv) starts with the provisional `Screened out` rows of [the earlier edition](https://github.com/nickbrazeau/POLIS/tree/406bf3f863dfcdd108560fbd5dbee00c0628411b/data/review). First flag notes containing `vaccin`, `immuniza`, `immunisa`, `LAIV` or `attenuat`, ignoring case (168 records). Add previous exclusions retrieved by `vg1` or `vc1` (44 more), then two title or immunogenicity leads, NCT02950688 and NCT03999554. The latter was already a separate registration link. Of the 214 flagged source records, 180 were reopened for review, five source records now link to four catalog entries and 29 retain a separate preliminary reason. These reasons include no enrolled participants, nonhuman material and observational exposure. All remain in independent screening.

[Publication tracing](../scripts/vaccine_links.py) covers all 230 `vg1` series and 170 trial registrations from `vc1` or reassessment. It uses GEO summary `pubmedids` and ClinicalTrials.gov references labeled `RESULT` and `DERIVED`. Background-only citations were omitted. The [ledger](../data/review/vaccine_links.csv) retains zero-link rows, study type and allocation where applicable. Two captures agreed on 232 distinct PubMed IDs. A link proposes a relationship and can refer to a secondary report. Every linked PMID has a screening row. A PMID found through several routes keeps one row with each route recorded.

## What the search can miss

The [external comparison](../catalog/reference-coverage.md) found that the original PubMed searches retrieved 7 of 72 eligible indexed reports, all about trial-assigned vaccination. None of the other routes added a matching publication. The [two broader searches](../catalog/reference-recovery.md) were designed after that result. They recover the 65 known indexed misses and bring many other citations into a separate eligibility screen. The expanded searches have no independent sensitivity estimate.

This was a targeted first pass. The title restrictions, English terminology, indexing, profiling terms and dependence on registry or repository links can miss eligible work, including older single-group trials, studies reporting conventional serology only and studies without an open deposit. Two of the four example articles were found through linked records without a direct PubMed query hit. They were already known during development. These examples cannot estimate sensitivity.

Before a formal synthesis, independently review the amended vocabulary, test broader non-omics and historical searches, include other vaccine-trial indexes and registries, and validate against separately identified studies. Inspect family and version relationships, all flagged exposures and relevant full texts. Re-run the [update checks](update.md) for later editions. The [22 December development analysis](search-validation.md) addressed the earlier question and remains historical.
