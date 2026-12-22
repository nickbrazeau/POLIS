# Verification and maintenance record

**Edition 2026-12-22.2 · 22 December 2026 UTC** · [Changes](../CHANGELOG.md) · [Reporting gaps](reporting.md) · [Running the checks](update.md)

The edition is a proposed amendment to a public evidence map. A clean rebuild establishes that the files agree. It does not verify every factual judgment in them. No scheduled maintenance cycles, formal votes, protocol registration, consented appointments, release DOI or permissions for reuse are claimed.

## Reproduce the evidence

From a clean, full Git clone of this edition run the following commands. Use a Python environment with Playwright for the optional browser check. [Setup instructions](update.md#1-verify-an-existing-edition) give the tested versions.

```sh
git rev-parse HEAD
make verify-edition
python3 scripts/verify_manifest.py --tracked
python3 scripts/audit_migration.py --check
python3 tests/browser_check.py
git status --porcelain
```

- `make check` validates and rebuilds all public products in memory, compares their bytes and runs the standard-library tests. `make verify` adds the primary search history, both supplementary attempts and an independent rehash of the manifest. `make verify-edition` also checks the December landing-page log, term comparison and fault reports. It makes no network requests. For later editions preserve the historical checks and point the edition-specific target to the appropriate frozen evidence.
- The manifest comparison requires a Git checkout. The migration comparison requires both historical commits. The other offline checks work on a copy without Git metadata. An empty status after testing confirms that the checkout was unchanged. Keep the version, command, exit status, failed cases, fix and rerun together.
- For a proposed change, run the offline checks on a new clone of the proposed commit. Exercise all five offline browser sizes after interface changes. Review exports, the displayed search date, all record dialogs and all screening totals. Preserve this as a manual release gate. A future CI job could invoke the same commands on proposed changes, with no credentials or writes to the reviewed branch. No workflow, scheduled job or automatic promotion is installed.

## What changed in the tables

The [row comparison](../data/review/history/2026-12-22.2/curation.csv) covers ten edited curation tables. The [comparison script](../scripts/audit_migration.py) reads Git objects at the [baseline](https://github.com/nickbrazeau/POLIS/tree/7331845d3cd267d16ee17632abd58110eb8cf95c) and [amendment](https://github.com/nickbrazeau/POLIS/tree/b20c3dc3d687be9adf9db8e143cdf90707a3188a). It reports the original and amended CSV record numbers with the header at row 1. It compares shared columns by exact value and lists added or retired columns separately. A reordered list or editorial change can therefore appear as a change. The [correction ledger](../data/review/corrections.csv) records the reasons for substantive decisions.

| Curation table | Unchanged on shared fields | Changed | Added | Removed |
| --- | ---: | ---: | ---: | ---: |
| Evidence records | 62 | 33 | 0 | 0 |
| Population claims | 74 | 6 | 16 | 0 |
| Resources | 43 | 7 | 3 | 0 |
| Overlap relationships | 16 | 3 | 0 | 0 |
| Requests | 9 | 0 | 0 | 0 |
| Collation tasks | 5 | 10 | 0 | 0 |
| Evidence sources | 368 | 1 | 29 | 0 |
| Registry triage | 108 | 1 | 0 | 0 |
| Archive triage | 476 | 0 | 20 | 0 |
| Supplementary routes | 20 | 0 | 19 | 0 |

The 80 original claims, 19 overlaps and nine requests previously lacked permanent row keys. They receive C001–C080, O001–O019 and Q001–Q009 in original order. The script checks that each mapping retains a shared study reference. This is a migration convention. Review the relationships separately. Record any later reassignment as a dated correction. The new audit tables have no baseline counterpart. Search identifiers and query changes have their own [history](search-validation.md), including a removed hit.

## External evidence checked

| Source | Observed result | Limits and next action |
| --- | --- | --- |
| [Upstream revisions](../data/review/history/2026-12-22.2/versions.json) | Three heads matched the revisions for HR-VILAGE, its duplicate map and the historical workbook. The pinned study metadata had 66 rows. All six selected subsets matched. | Check changed files and consequences before advancing any pin. The head comparison alone does not audit workbook contents. |
| [Citation links](../data/review/history/2026-12-22.2/links.csv) | Of 398 source rows, 231 PubMed links represent 230 PMIDs, 62 registry links are covered by the 109-trial comparison, and 11 PMC sources have an identifier crosswalk. Of the other 94, 67 returned HTTP 200, 24 redirected and three returned HTTP 403 on HEAD. | The [link checker](../scripts/audit_links.py) records the first response without following redirects. Review destination identity, redirects and access conditions manually. A reachable site can still describe a different record. |
| [PubMed notice links](../data/review/notices.csv) | The comparison found 15 directional links or self classifications. The citation and trial audits reported no difference in their selected fields. | The notice count includes both directions and publication types. Check the original, correction, linked version and affected claims. |
| [Crossref updates](../data/review/history/2026-12-22.2/updates.json) | Of 230 citations, 14 lack a saved DOI. Of 216 DOIs, 214 matched directly. Two single lookups returned alternate DOIs. Eleven directional links comprise six correction, one erratum and four version links. No retraction link was returned for the exact matches. | The [Crossref documentation](https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/) describes coverage limits. Reciprocal and same-DOI links can describe one event. Review publisher notices before changing a record. |
| [Report and archive evidence](metadata-audit.md) | Located claims, selected report passages, archive counts and aggregate comparisons are retained with units and source locators. | The data steward must resolve access, timing, measurement overlap and conflicting classifications before any use. |

The three HEAD refusals remain in the log. Public pages identified the [ICPSR collection](https://www.icpsr.umich.edu/web/ICPSR/studies/36365/versions/V1), [JAMA record](https://jamanetwork.com/journals/jama/fullarticle/191957) and [CDC archive entry](https://stacks.cdc.gov/view/cdc/248523). A landing page does not verify the content of the cited CDC page, authorize downloads or remove the need to examine redirects.

The first Crossref attempt stopped on an identifier mismatch. The retained capture records the supplied DOI and the candidate separately. For [PMID 4868123](https://pubmed.ncbi.nlm.nih.gov/4868123/) and [PMID 4870515](https://pubmed.ncbi.nlm.nih.gov/4870515/), Crossref returned [the first JAMA record](https://doi.org/10.1001/jama.1968.03140130001001) and [the second JAMA record](https://doi.org/10.1001/jama.1968.03140130007002), respectively. Journal, date, volume, issue and starting pages 1089 and 1095 agreed. Preserve the possible aliases, avoid creating additional reports and obtain an independent bibliographic check before recoding.

## Checking the measurement gaps

The [fault audit](fault-testing.md) exposed missing measurement labels that remained syntactically valid. A later, separate [term check](../scripts/audit_terms.py) reads headings and summaries from 230 PubMed records, 109 registrations and 12 GEO series. Two inputs, the reviewer cache and a new live lookup, gave identical [term observations](../data/review/history/2026-12-22.2/terms.csv) and [worklists](../data/review/history/2026-12-22.2/term-review.csv). All 351 identifiers were accounted for. Summaries were available for 330. No abstracts or copied passages are included.

The script compares a published list of patterns with every available title and summary first. It then associates observations with cited PMIDs, linked trials and linked GEO series. It checks the mapped measurement categories and the two specific subtype labels. Broad and unresolved subtype classifications fall outside the term dictionary.

- Of 159 measurement tags, 82 had a corresponding term at a linked source and 77 needed a full-source check. Another 130 record–term pairs had a term outside the catalog tags.
- Of 77 specific subtype tags, 64 had a corresponding term and 13 needed a full-source check. Another 19 pairs had wording outside the catalog tags.
- Terms can refer to another arm, background discussion, an intention or a negative finding. A missing term can reflect vocabulary or incomplete abstracts. Use the locators to inspect the source. Never automatically add, remove or verify a tag.
- Retrospectively, terms would prompt examination of four of eight missed measurement deletions in the first draw and six of eight in the second. The [recount](../scripts/audit_quality.py) also identifies the matched subtype omissions. The originally measured scores remain unchanged. Keep the prompts away from independent reviewers until their first assessments are locked.

## Operating a future update

The [governance record](ai-and-governance.md) identifies the responsibilities and vacant roles. The following is a proposal pending agreement. The primary search ran on 22 December 2026 from 18:09:25 to 18:10:22 UTC. A second complete capture started at 18:13:06 UTC. This tests short-interval repeatability only. No day-separated run or monthly cycle is claimed.

| Trigger | Responsible role | Record and action |
| --- | --- | --- |
| First two prospective cycles | Review lead and search curator | After registration and staffing, test two monthly cycles. Compare coverage, delays, staff capacity and missed records before adopting quarterly reruns. Agree on a review date and publish any revision to cadence. |
| New release, changed registration, erratum, new version or report of an error | Curator and independent checker | Log the trigger on receipt. Examine the affected report, claim and linked studies. Record the evidence, impact, action and resolution. Retain the old entry with history. |
| Retraction, withdrawal, unexpected loss or access concern | Review lead and data steward | Flag the affected claim and suspend its use while assessing implications. Preserve the public citation and prior status. Record any exclusion, reopened decisions, revised summaries and permitted handling of source material. |
| Incomplete service response, outage or missed cycle | Maintainer | Keep the last reviewed edition visible. Save times, service, parameters, partial status and failure. Rerun into a fresh location. Do not suppress a loss by resetting the baseline. |
| Each completed search | Assigned reviewers, adjudicator and checker | Triage every addition, removal and changed record. Reassess linked evidence, reconcile independent decisions, update extraction and appraisal, and report remaining cases. Unchanged records remain traceable to their last review. |
| Release or no-change conclusion | Maintainer and independent release reviewer | Verify the staged diff, date, edition, attribution, tests, checksums and linked issues. Record what changed, what stayed the same and whether conclusions changed. Publish a dated no-change record when appropriate. A tag or DOI needs separate approval. |
| Capacity or scope changes | Review lead | Review feasibility at least annually. Document any pause, restart, supersession or retirement with its reason, last verified search and unresolved work. |

The [update instructions](update.md) give the rerun commands. Keep every attempt with the prior commit, start and finish times, status per source, membership differences, unresolved records, amendment rationale and responsible reviewers. Search execution, human decisions and release approval are separate records.
