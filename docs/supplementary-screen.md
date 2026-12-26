# Additional public literature screen

**26 December 2026 · Retrospective addition after the external search test**. [Eligibility criteria](protocol.md#eligibility-for-the-first-synthesis) · [Original comparison plan](reference-test.md) · [Reading rules](reference-reading.md)

The existing map used targeted queries. It found only 7 of 73 external comparison reports. Most unrepresented reports concerned assigned vaccination. The owner accepts further AI screening and prioritizes clear study eligibility. Keep the earlier search, comparison, counts and readings intact. Report the following work as an additional search and screen. All earlier references are now development material. A later retrieval of a missed paper cannot change the earlier test or validate a replacement strategy.

## Identify reports

Run two further PubMed searches without date, language, availability or assay limits. A count-only feasibility check preceded this plan. A candidate timing clause returned a missing-term warning for the word `before`. Remove it and use the following explicit clauses. Both revised terms returned translations and counts without warnings. As with the earlier methods, records indexed solely as animal studies are filtered from these two searches. A mixed human and animal record can remain.

- Let `V` mean `("Influenza Vaccines"[MeSH Terms] OR ((influenza[tiab] OR flu[tiab]) AND (vaccin*[tiab] OR immuniz*[tiab] OR immunis*[tiab])))`.
- Let `H` mean `NOT (animals[mh] NOT humans[mh])`.
- **vt1** uses `V AND (clinical trial[pt] OR randomized controlled trial[pt] OR controlled clinical trial[pt] OR random*[tiab] OR trial[tiab] OR trials[tiab] OR placebo[tiab] OR interventional[tiab]) H`. It removes the required timing phrase.
- **vt2** uses `V AND (immunogenic*[tiab] OR seroconver*[tiab] OR prevaccin*[tiab] OR pre-vaccination[tiab] OR postvaccin*[tiab] OR post-vaccination[tiab] OR baseline[tiab]) H`. It removes the required trial label and can retrieve many observational studies.

Require complete unique identifier lists, repeat the capture, retain translations, timestamps and digests and record discrepancies. Check the [NCBI retrieval limit](https://www.ncbi.nlm.nih.gov/sites/books/NBK25499/) before accepting a capture. Do not truncate. These searches can still miss older papers without informative metadata, reports with different vocabulary, non-indexed papers and unidentified companion publications.

Also use all identifiable reports from the two [external source frames](reference-sources.md), including publications beyond the earlier sampling caps. This route includes the controlled study references. Keep their source keys. Identify papers by exact PMID or verified DOI, preserve aliases and separate conflicting identities. Deduplicate across routes and against the main screening ledger. Keep all identification routes. Do not convert a trial reference, author, topic, or matching group size into a publication match.

## Assess the additional records

This is a supplementary bibliographic eligibility assessment. Use original readings for the main ledger. For records outside that ledger that already have a locked pair of external readings, reuse that pair, evidence and any adjudication. Report this dependence explicitly. Do not vote afresh merely because an outcome is unclear. Keep original screening and external classifications separate if both exist.

Every other report outside the main ledger receives two independent AI readings and a third judgment on code differences. Use the same [criteria and reason codes](reference-reading.md) as the external reading. Provide masked, numbered material in different orders. No comparison hits, query terms, other decisions or earlier source lists go to the two readers. Restrict public article metadata to non-operational descriptions of human study design and repeated host observations. Limit excerpts to the title, publication type and up to seven prioritized abstract sentences. Screen every record, including files without useful abstracts. An incomplete excerpt alone cannot establish an exclusion. Keep the source, time, digest, pointers, opinions and disagreements.

Report actual evidence of study assignment and repeat observations. Exclude studies of routine vaccine uptake, natural experiments and community exposure alone. Do not infer assignment from vaccination status or the indexed trial label alone. Preserve distinct phases for vaccination followed by controlled infection. A positive decision records eligibility support within the material read. It does not establish quality of the entire study. No added report automatically supplies a study-level count or a data release. Keep provisional publication IDs separate from claims about independent studies or participants. No participant files are published.

## Report separately

Reconcile query occurrences, overlap, earlier matches, additional papers, independent reading pairs, original evidence reuse, missing text, adjudications, exclusions, unresolved reports and supported reports. Distinguish retrieval by the two searches from importing citations in the reference list itself. Show earlier misses subsequently located by each route. Treat this comparison as diagnostic because their identifiers were already known. Retain a visible boundary between these additional reports, the [main record flow](../catalog/review-progress.md) and the [stricter comparison](../catalog/confirmation.md).
