# Rebuilding the additional bibliography

**26 December 2026** · [Selection plan](supplementary-screen.md) · [Assignment totals](../catalog/additional-sources.md) · [Notice actions](../catalog/publication-status.md) · [Original comparison](../catalog/reference-coverage.md)

## What each record means

The [combined list](../catalog/additional-sources.csv) is a union of publications and distinct journal versions. The two searches contribute 11,122 PMIDs and the [source bibliographies](reference-sources.md) contribute 708 identified publications. Of those, 421 appear in both. Sixteen unresolved source entries remain visible in the earlier [occurrence table](../data/review/history/2026-12-26.18/reference/occurrences.csv). None supplies a new publication address.

Match exact PMIDs and verified DOI aliases. The six earlier records with an additional DOI in the external bibliography match by PMID. One main record uses a [PubMed Central address](https://pmc.ncbi.nlm.nih.gov/articles/PMC6810285/) and matches by DOI. Two shared DOIs each span two journal issues. Reciprocal PubMed version links support keeping the PMIDs distinct. The checks stop on any other shared identifier or conflicting assignment. Matching titles, registration numbers or population sizes cannot establish that two records are the same publication.

| Field | What to look for |
| --- | --- |
| `queries`, `sources`, `reference` | Each query and source bibliography, and the key for the earlier reference register. A blank means no documented appearance by that route. |
| `year`, `year_basis`, `indexed_on`, `era` | Use the bibliographic year for era. An issue year can be later than the public indexing date. For a missing article year on a book entry, check book publication or contribution year. Retain the separate indexing date. |
| `category` | `main` preserves the earlier screening, `panel` reuses a locked external pair and `pair` requires new masked readings. |
| `database`, `identifier`, `stage`, `main_status` | Original key and stage when the main ledger has a match. An earlier decision remains historical evidence even when a later review or notice restricts use. |
| `panel_selected` | Membership in the earlier 492, including earlier work that could not enter the comparison. No new vote was solicited for a report that already had a locked pair. |
| `report_id`, `batch`, `material` | The first two are private reading assignments expressed as opaque public keys. They identify neither a study nor a participant. Material class refers to the excerpt available to the agents. |
| `publication_status` | Check for indexed corrections, notices, concerns, retractions and other versions independently of the reading. DOI-only entries are outside this check. |

## Evidence for the readings

The [assignment](../data/review/history/2026-12-26.20/reading-list/assignment.json) records file and order digests at assignment. Reviewers saw the [criteria](reference-reading.md) and the material in their own assigned order. They had no search membership, evidence-map status or prior votes. A publication can disclose its own study design and provenance. Separate codings can share model errors. No person has verified these judgments.

Order eligible reading assignments by the SHA-256 digest of the compact JSON array of `POLIS-bibliography-supplement-1` and PMID, or DOI in the absence of a PMID. Assign consecutive U numbers and batches of 442, with a shorter final batch. Within a batch each order sorts the digest of `POLIS-supplement-1`, the batch and reader code as one string, and the U number. Only differences in code go to the adjudicator.

For each of 9,946 new PubMed citations, retain the digest of the selected bibliographic fields and the source response, date and request. Use the original [article register](../data/review/history/2026-12-26.18/reference/articles.csv) for the 203 identified references beyond the original sampling limits and outside the main ledger. Of the 9,946, [338 lacked an abstract](../data/review/history/2026-12-26.21/supplementary/abstract-unavailable.csv). Europe PMC searches for these PMIDs yielded no added abstract. For another 1,515 PubMed records the selector retained no abstract sentence. These are distinct sources of missing evidence. In total the agents received 8,093 files with an excerpt, 997 with only a title and any publication type, 854 with only publication type and two with no usable text. All files kept their place in the assignment.

The [passage selector](../scripts/bibliographic_passages.py) limits the material to a title, publication type and up to seven nontechnical abstract sentences prioritized for study assignment and observed follow-up. It can omit important context. It assigns no eligibility decision. Positions in [lines.csv](../data/review/history/2026-12-26.20/reading-list/lines.csv) refer to the title, publication type, original abstract sentence number or an availability statement. [File digests](../data/review/history/2026-12-26.20/reading-list/files.csv) bind the numbered material. Passage text and raw XML remain local.

## Reading the decisions

Start with [the report](../catalog/additional-review.md). The [combined decisions](../catalog/additional-screening.csv) retain each publication and its retrieval routes. The two compact exports in the offline catalog are the [additional reports](../catalog/additional-inclusions.csv) and [comparisons with earlier readings](../catalog/additional-comparison.csv). Other uncertain, excluded and suspended records remain in the full table. Filter [alerts](../catalog/additional-alerts.csv) by `decision`, `main_status` and `publication_status` before using a claim.

| Columns | Meaning |
| --- | --- |
| `file_id`, `first`, `second`, `adjudication` | E identifies an earlier [external pair](../data/review/history/2026-12-26.18/reference/readings.csv). U identifies a [new pair](../data/review/history/2026-12-26.21/supplementary/readings.csv). A third opinion appears only for differing codes. Blank fields on a main record indicate that no external pair exists. |
| `abstract_evidence` | For the 9,946 new PubMed files, distinguish an excerpt, a source with no abstract and a source with no selected sentence. Blank for other evidence sources. The local replay checks this distinction against original responses. |
| `code`, `decision`, `pathway`, `basis` | The settled bibliographic reading and its [interpretation](reference-reading.md). `difference` records the original disagreement. The third reader can resolve reasons within an agreed decision. |
| `first_lines`, `second_lines`, `adjudication_lines` | For eligible opinions, a slash separates assignment and actual repeated observation evidence. A vertical bar separates positions within a set. Find the positions in the [E line index](../data/review/history/2026-12-26.18/reference/lines.csv) or the [U line index](../data/review/history/2026-12-26.20/reading-list/lines.csv). |
| `prior_decision`, `comparison`, `main_ids` | Earlier main decision expressed in the same three classes, or `unavailable`. Match by publication. The same publication can have an earlier and a later reading. The file with an earlier unavailable decision was never eligible for a direct comparison. |
| `use`, `polis_id`, `reserved_id` | Preserve earlier decisions on main matches. Suspend publications linked to retractions or editorial concern. Exclude notice records themselves. Additional eligible publications receive provisional IDs in order of masked file key. Never renumber this [address list](../data/review/history/2026-12-26.21/supplementary/addresses.csv) on an update. Preserve a retired number in `reserved_id` and append new numbers after the highest existing number. Stop for review on a changed publication key. |
| `publication_registries`, `assessment_registrations`, `registries` | Trial numbers mentioned in citation metadata, extracted in the main review and their union, respectively. An index mention alone does not establish a study link. |
| `possible_links` | Other addresses with references to the same registry ID in unsuspended included publications, existing main extractions or curated registrations. Shared identifiers are leads. Reports may cover different participants or mention other trials. Missing links can reflect omitted metadata. |
| `related_notices`, `other_versions` | Captured links, publication types and references from a related notice. Link direction matters. Check other versions even when both reports met eligibility. |
| `notice_pmid`, `notice_url`, `notice_effect`, `notice_action` | [Notice review](../data/review/history/2026-12-26.21/supplementary/impact.csv) for eligible additional publications with corrections or retractions. Earlier main records use the [original assessments](../data/review/history/2026-12-26.20/publication-status/impact.csv). |

Run `python3 scripts/build.py --check` to replay the frozen votes, evidence references, reported statistics, notices, links and the [combined register](../catalog/all-records.csv). The replay checks the order assigned to each reader, the set of disagreements, the third reader’s submission time and every cited position. For eligible opinions each citation set must point to substantive evidence. The assignment citation can use the title, while repeated observations require an abstract sentence. The same sentence can support both. It cannot verify from a digest whether the reader interpreted the original correctly.

## Verification and further updates

Run `python3 scripts/supplementary_records.py` with no network access. It checks identifier sets, routes, dates, source relationships, digests, positions, evidence classes and notice status. The [search replay](search-validation.md#replay-the-frozen-comparison) checks the earlier result separately.

To check current metadata, use an unused private path. The command makes 248 rate-limited PubMed requests for the frozen identifiers. Allow for upstream changes and follow the [NCBI use guidance](https://www.ncbi.nlm.nih.gov/books/NBK25497/). It preserves fresh XML, request digests and a difference table locally. Do not add these files to Git.

```sh
python3 scripts/check_bibliography.py .work/bibliography-update --collect
```

An exit status of 0 means the digests and selected fields match, 1 means at least one difference and 2 means an incomplete check. Without `--collect`, the same command checks original local responses named by each request URL's SHA-256 digest and a `.xml` suffix. The release run replayed 13,602 publications, all 9,946 new masked PubMed files and their pointers. The separate command `python3 scripts/check_reference_material.py .work/original-citation-cache` requires the original URL-derived response files and metadata receipts, held locally. It reproduced all 708 external citations, 492 original reading files and the other 203 assigned files from 34 original responses. Together the two checks reproduce all 10,149 new reading files. Public hashes alone cannot prove a reading was correct. A new capture cannot silently change a frozen assignment.

## When a notice changes use

Use the publication’s own correction links and publication types. Include explicit notices pointing to an earlier record. Suspend work linked to a retraction, partial retraction or expression of concern. Separate the notice itself from the article. For an erratum, inspect what changed and which population, claim or interpretation it affects. Preserve all earlier decisions. A new version, a new alert or a change to a source requires a dated review before further use. The [notice assessments](../data/review/history/2026-12-26.20/publication-status/impact.csv) document the effect for the 15 original inclusions with corrections or concerns.

A single publication can have several notices. Read all actions together. The compact tables show the most restrictive effect in this order, from suspension through unresolved impact, analysis, interpretation, editorial and administrative changes. Each notice has a separate row in the appropriate assessment file. An indexed status without a separate notice uses the publication’s status evidence. Journal versions follow the reciprocal `UpdateIn` and `UpdateOf` links, regardless of identifier order.

The 754 earlier extractions are retained as a record of decisions. The [editorial concern](https://pmc.ncbi.nlm.nih.gov/articles/PMC3368519/) affecting P0348 suspends reuse even though that report was originally included. The stricter set had already set it aside. When a correction could not be read, the impact stays unresolved. For FLU010, [the notice](https://pubmed.ncbi.nlm.nih.gov/39855249/) leaves C026 and C027 provisional. The [P0024 notice](https://pmc.ncbi.nlm.nih.gov/articles/PMC12645972/) concerns affiliation. For P0005, consult the [revised statistical interpretation](https://academic.oup.com/cid/article/69/1/195/5497806) before reading the earlier results.
