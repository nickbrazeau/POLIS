#!/usr/bin/env python3
"""Optional live check of public GEO metadata. Prints aggregate counts only.

No downloads of expression files. Never stores an individual label, sample title
or contact in the output. Identifiers used for counting live only in memory.
"""
import argparse
import csv
from collections import Counter
from pathlib import Path
import sys
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "data/review/geo_fields.csv"
SUBJECTS = ("subject id", "subject", "patient")
TIMES = ("time point", "timepoint", "time [days]", "time p.i.", "study date", "time_hpi", "day")
FIELDS = [
    "accession",
    "samples",
    "characteristic_names",
    "person_field",
    "person_labels",
    "time_field",
    "time_labels",
    "distinct_pairs",
    "missing_person",
    "missing_time",
    "missing_study_group",
    "extra_pair_rows",
]


def series_rows(lines):
    """Extract only structured characteristics from sample metadata."""
    sample = None
    for line in lines:
        if line.startswith(b"^SAMPLE = "):
            if sample is not None:
                yield sample
            sample = {}
        elif sample is not None and line.startswith(b"!Sample_characteristics_ch1 = "):
            text = line.decode("utf-8", "replace").partition(" = ")[2].strip()
            key, colon, value = text.partition(":")
            if colon:
                sample[key.strip().lower()] = value.strip()
    if sample is not None:
        yield sample


def summarize(accession, rows):
    fields = Counter()
    people, times, pairs = set(), set(), set()
    n = grouped = 0
    for row in rows:
        n += 1
        fields.update(k for k, v in row.items() if v)
        person = next((row[k] for k in SUBJECTS if row.get(k)), "")
        when = next((row[k] for k in TIMES if row.get(k)), "")
        if person:
            people.add(person)
        if when:
            times.add(when)
        if person and when:
            grouped += 1
            pairs.add((person, when))
    if not n:
        raise ValueError(f"{accession} returned no sample metadata")
    key = next((k for k in SUBJECTS if fields[k]), "")
    point = next((k for k in TIMES if fields[k]), "")
    return dict(
        zip(
            FIELDS,
            (
                accession,
                n,
                "|".join(sorted(fields)),
                key,
                len(people) if key else "",
                point,
                len(times) if point else "",
                len(pairs) if grouped else "",
                n - fields[key] if key else "",
                n - fields[point] if point else "",
                n - fields["study group"] if fields["study group"] else "",
                grouped - len(pairs) if grouped else "",
            ),
        )
    )


def rows_from_geo(accession):
    """Stream public characteristics. The caller retains only aggregate metadata."""
    params = urllib.parse.urlencode(dict(acc=accession, targ="gsm", form="text", view="brief"))
    url = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?" + params
    request = urllib.request.Request(url, headers={"User-Agent": "POLIS-study-catalog/1.0"})
    with urllib.request.urlopen(request, timeout=180) as response:
        yield from series_rows(response)


def read_geo(accession):
    return summarize(accession, rows_from_geo(accession))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", nargs="*", help="GEO series from data/review/geo.csv (default all)")
    args = parser.parse_args()
    with (ROOT / "data/review/geo.csv").open(encoding="utf-8", newline="") as handle:
        series = {r["accession"]: int(r["geo_samples"]) for r in csv.DictReader(handle)}
    unknown = set(args.series) - set(series)
    if unknown:
        parser.error("Uncatalogued series " + ", ".join(sorted(unknown)))
    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    for accession in args.series or series:
        for attempt in range(3):
            try:
                record = read_geo(accession)
                break
            except (ValueError, OSError):
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
        if record["samples"] != series[accession]:
            raise ValueError(f"{accession} differs from the pinned count. Review the live series first.")
        writer.writerow(record)
        sys.stdout.flush()
        time.sleep(0.5)


if __name__ == "__main__":
    main()
