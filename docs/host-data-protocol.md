# Local collation of public human host measurements

**Technical plan, 26 December 2026** · [Evidence map](../README.md) · [Source selection](open-data-plan.md) · [Public sample-sheet rules](../data/review/sample_sheets.csv)

This companion to the review checks whether existing public human expression measurements can be organized by sample and nominal visit. It is a retrospective engineering exercise. File exploration and an earlier unfinished draft preceded this plan. It does not test an effect, link people across studies, infer clinical risk or provide experimental instructions.

## Inputs and scope

Start with the 14 source series for which POLIS already has aggregate visit counts. Use only public host expression matrices, sample annotations, platform annotations and a versioned human gene lookup. Use the listed influenza subset of a mixed release and keep assigned vaccination distinct from infection. Preserve study, series, specimen, cell fraction and assay context. A listed series, a gene matrix and an eligible study are three distinct units. Keep technical checks separate from eligibility and from a decision about the rights to reuse data.

Treat the [NCBI molecular data policy](https://www.ncbi.nlm.nih.gov/home/about/policies/#data) and [EMBL-EBI terms](https://www.ebi.ac.uk/about/terms-of-use/) as repository-level evidence. Both leave third-party rights with the source owners. Cite the source records, record a checksum and byte length for each file, and keep the local build separate from publication. Exclude controlled or restricted files, personal attributes, biological sequences and private lab systems. Publish only code, source provenance and aggregates. No permission for redistribution of any participant data is assumed.

## Selection and quality checks

1. Read the submitted sample annotations and match the [saved totals](../data/review/sample_sheets.csv). Require an explicit one-to-one match between sample identifiers and expression columns. Refuse positional joins, ambiguous identifiers or inferred matches across deposits. Retain an unresolved series in the audit with its reason.
2. Keep labels scoped to their own accession and any necessary cohort subdivision. A label may describe a study episode. Preserve the original visit, nominal time and reference event. Convert explicit hours or days to a common unit without rounding, interpolation or aligning unlike reference events. Count one distinct visit per label and time, regardless of replicate or fraction count.
3. Record unlinked, out-of-scope and empty columns. Keep technically usable observations for labels with repeated visits, flag replicate rows, missing or changing group labels, uncertain assignment and possible overlaps. Keep each tissue separate. Report a conservative subset requiring a reference and two distinct later visits, an unambiguous label and no known group conflicts. Distinguish study-level availability from individual-level completeness.
4. Map human features using explicit gene identifiers or unique human matches from a dated annotation. Retain only unambiguous feature-to-gene mappings. Report mapping loss and multiplicity. Summarize multiple normalized probes per gene by the sample median. Keep counts and processed measurements separate, preserve their reported scales and mark missing entries. Never silently replace a missing value by zero.
5. Deliver a common sample index and gene axis with readable source-specific values. Report dimensions, shared feature coverage, exclusions and unresolved cases. Never add the label denominators to report distinct people. Do not fit a pooled model, infer cross-study comparability or substitute another study’s measurements. A sensitivity subset is a technical filter and cannot establish permission, attribution or biological comparability.

The [release ledger](../data/releases.csv) and [overlap register](../data/overlaps.csv) remain the starting points for assessment of other modalities and controlled resources.
