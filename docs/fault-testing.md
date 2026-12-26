# What the offline checks catch

**22 December 2026 · Engineering audit for edition 2026-12-22.2**

The fixed list met the proposed target. The fresh draws both fell short. The largest weakness was a plausible deletion from a study's list of measurements. A valid term can be missing from a syntactically correct record. A new [source comparison](verification.md#checking-the-measurement-gaps) identifies some of these cases for review.

| Test group | Deliberate detections | Missed | Interpretation |
| --- | ---: | ---: | --- |
| [Fixed data errors](quality/primary.csv) | 69/73 (94.5%) | 4 | The list was available during development. The local proposal was at least 90%. |
| [First seeded draw](quality/primary.csv) | 48/64 (75.0%) | 16 | The local proposal of at least 80% requires 52 detections out of 64. |
| [Sensitivity draw](quality/sensitivity.csv) | 49/64 (76.6%) | 15 | Same design, different seed. Fifteen target and class pairs occur in both draws. Do not pool the draws. |
| Active software changes | 15/15 | 0 | Thirteen unit test failures and two offline browser assertions. The sixteenth site, K3, was retired when numbered DataCite pages were replaced by cursors. |
| Inert text and arithmetic sentinels | 10/10 | 0 | Separate from scientific data errors. |
| Valid controls | 4/4 accepted | — | Unchanged tree, one valid synthetic vote, punctuation and source ordering. |

## Design and limits

The [switches](../scripts/fault_cases.py) and [runner](../scripts/fault_audit.py) were frozen in [c95a2d2](https://github.com/nickbrazeau/POLIS/tree/c95a2d2b54ba041968497aa98fdc841e10b163b0). The full commit ID was the seed. A sensitivity run appended `-sensitivity`. An earlier development draw used `POLIS-2026-12-22.2-fresh-v1`. The two scored draws exclude its targets within class and those of the corresponding fixed class. Both use the same previously developed error families. A seeded draw tests additional locations in the same edition. It is neither an independent audit of scientific content nor an estimate of the error rate in the catalog.

The harness copies the public tree into a temporary directory for each experiment. It changes one case at a time, runs the catalog validator and regenerates the products and checksums before the tests. A coherent identifier substitution can span several files. A changed digest alone never earns a detection. Only a validation rejection, a test assertion without simultaneous test errors or the designated browser assertion counts. Crashes, infrastructure errors, retired sites, unapplied or equivalent edits and failed controls are reported separately. Validate the baseline first. The exit code reports execution problems and failed controls. Survivors require review even if the process exits successfully.

The [initial primary](quality/initial-primary.csv) and [initial sensitivity](quality/initial-sensitivity.csv) runs each reported eight test errors. An overlap deletion reduced the sampler's own frame below the number it needed. The [repair](https://github.com/nickbrazeau/POLIS/commit/b20c3dc3d687be9adf9db8e143cdf90707a3188a) moved that self-test to a synthetic frame. All original case specifications and seeds were retained. Exactly eight outcomes per run changed, each from a test error to a failing overlap count assertion. No control was rejected. No case crashed on repeat. An overlap **count** test can still miss a simultaneous replacement that preserves the count.

The fixed list follows the original audit's 73 semantic edits with migrated keys and count definitions. N5 targets C013. The [baseline assessment](plan-review.md) separates 30 deliberate rejections from two crashes in the original exercise. Changes to the tables, test coverage and harness limit direct historical comparison. The thresholds are engineering targets. No scientific conclusion follows from crossing one.

## Per-class results

| Fixed class | Validator | Test assertion | Missed |
| --- | ---: | ---: | ---: |
| Subtype | 3 | 1 | 0 |
| Citation | 5 | 0 | 0 |
| Accession | 6 | 0 | 0 |
| Access | 6 | 0 | 0 |
| Population | 7 | 0 | 0 |
| Year | 3 | 0 | 1 |
| Overlap | 2 | 1 | 0 |
| Duplicate | 2 | 0 | 0 |
| Registry | 3 | 0 | 1 |
| Search hit | 3 | 0 | 0 |
| Query | 2 | 0 | 0 |
| Source URL | 4 | 0 | 0 |
| Release assignment | 5 | 0 | 0 |
| Scope label | 1 | 3 | 0 |
| Other metadata | 10 | 2 | 2 |

The four fixed misses were a plausible study year (Y4), an invented registry rationale (T4), a different short paper title (G3) and a wrong archive triage explanation (G13). Verify study dates against the appropriate source. Recheck titles with `audit_citations.py`. Independently re-read the evidence behind registry and archive judgments. A word blacklist or a forced publication-year match would reject legitimate changes.

| Each fresh class has eight cases | Primary detected | Sensitivity detected |
| --- | ---: | ---: |
| Access | 8 | 8 |
| Citation URL | 8 | 8 |
| Measurement deletion | 0 | 0 |
| Overlap deletion | 8 | 8 |
| Population change | 3 | 5 |
| Release count | 8 | 8 |
| Subtype | 5 | 4 |
| Year | 8 | 8 |

The population failures involve plausible values without sufficient independent constraints. Preserve the cited population, exact denominator, locator and source version for each check. Assess the missing measurement and subtype cases against the full report and relevant arm. The next evaluation should vary the error families as well as the locations and include valid metadata changes. An independent maintainer should set aside the new cases before revising the checks.

## Reproduce the audit

Run `python3 scripts/audit_quality.py` on this edition to regenerate all counts, verify the recorded draws and compare the two attempts without injecting faults. It separately reports the retrospective term prompts. The tables preserve the result for each case, including the failed attempts.

For a full repeat, use a clean copy of [b20c3dc](https://github.com/nickbrazeau/POLIS/tree/b20c3dc3d687be9adf9db8e143cdf90707a3188a) with the [browser dependencies](update.md#1-verify-an-existing-edition). The runs used Python 3.13.5, Playwright 1.61.0 and Chrome 159.0.8154.113 on macOS. Run the commands from the root of that copy. Use a fresh output path each time.

```sh
seed=c95a2d2b54ba041968497aa98fdc841e10b163b0
python3 scripts/fault_audit.py .work/primary.csv --seed "$seed" --browser --jobs 3
ids=$(python3 -c 'import sys
sys.path.insert(0,"scripts")
from catalog import catalog
from fault_cases import sampled_cases
print(" ".join(c.code for c in sampled_cases(catalog(),sys.argv[1])))' "$seed-sensitivity")
printf '%s\n' "$ids" | xargs python3 scripts/fault_audit.py .work/sensitivity.csv --seed "$seed-sensitivity" --jobs 2 --only
```

Use `--channel chromium` with bundled Chromium. A run without `--browser` does not exercise the JavaScript assertions. The historical rerun uses the pinned code to avoid conflating later tests or additional documentation with the observed outcome.
