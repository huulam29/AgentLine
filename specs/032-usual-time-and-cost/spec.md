# Feature Specification: What a Run Usually Takes

**Feature Branch**: `overnight/2026-12-25`
**Created**: 2026-12-24
**Status**: Built during the overnight session the user asked for on 2026-12-24; for review

I press Start and don't know whether to wait or to get a coffee, or whether this costs a cent or a dollar.

## Requirements

- **FR-001**: Start a run says what the pipeline usually takes: "Usually takes about 40 seconds and costs about $0.02."
- **FR-002**: While a step works, the run page says how long that step usually takes, if that is 8 seconds or more.
- **FR-003**: Both come from the last 12 finished runs (the median), and from no fewer than 3; with fewer, nothing is said.
- **FR-004**: Waiting for a person, a chat answer or an event isn't counted. Steps that work side by side count once.
- **FR-005**: A cost of zero is left out: a subscription or a provider that doesn't say isn't "free".

## Decided here, open to the reviewer

- *Round words, not numbers to the second*: it is a guess from past runs.
- *The median, where a list's estimate uses the average*: one run is a typical one; a sum over many rows needs the average.
