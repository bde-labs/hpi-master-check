# hpi-master-check

Check a saved FHFA House Price Index master CSV for row shape, base period, and series gaps.

[![Checks](https://github.com/bde-labs/hpi-master-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/hpi-master-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing. Pass a file on your machine.
uvx --from git+https://github.com/bde-labs/hpi-master-check hpi-master-check path/to/input

# Or install as a CLI command, then pass a local file
pipx install git+https://github.com/bde-labs/hpi-master-check
hpi-master-check path/to/input

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/hpi-master-check.git && cd hpi-master-check
python3 -B -m hpi_master_check samples/warn/master.csv
```

`uvx` and `pipx` do not ship the bundled samples. Pass a file that already exists on your machine. A file with no errors prints nothing and exits 0. After you clone the repository, the warn sample also exits 0 and prints:

```
suppressed info line 8: index_nsa is blank and the note says the value is suppressed
base-missing info line 4: series non-metro/all-transactions/quarterly/State/XA has no row at base period 1995 Q1
stale-series warning line 10: series traditional/expanded-data/quarterly/MSA/99010 ends 1991 Q4; latest quarterly period in the file is 2000 Q2
base-missing info line 11: series traditional/all-transactions/quarterly/MSA/99020 has no row at base period 1995 Q1
period-gap warning line 12: series traditional/all-transactions/quarterly/MSA/99020 has no row for 1999 Q4 (missing: 1)
stale-series warning line 12: series traditional/all-transactions/quarterly/MSA/99020 ends 2000 Q1; latest quarterly period in the file is 2000 Q2
undocumented-type info line 2: hpi_type manufactured is not in the FHFA dictionary (rows: 2)
tab-note info line 9: note is a single tab (rows: 2)
note-text info line 7: note "Note: Fewer than 1,000 repeat-sales records have accumulated up to this quarter" (rows: 1)
note-text info line 8: note "Note: Index value suppressed due to too few repeat-sales records in the sample for this quarter" (rows: 1)
total base-missing: 2
total note-text: 2
total period-gap: 1
total stale-series: 2
total suppressed: 1
total tab-note: 1
total undocumented-type: 1
```

An offline checker for a saved FHFA House Price Index master CSV. Download your own copy and run this tool with Python 3.9 or later; it uses only the standard library. It never downloads data or writes files. The samples contain invented IDs and values. This tool is not endorsed by FHFA.

```sh
python3 -B -m hpi_master_check path/to/hpi_master.csv
bash check
```

Exit status 0 means no errors were found, including when warnings or informational findings exist. Status 1 means at least one error was found. Status 2 means invalid input, an unreadable file, or invalid command usage. Each finding has the form `code severity line N: message`. Row findings appear in file order, followed by series findings in order of each series' first accepted row, then summaries. Totals follow as `total code: count`, sorted by code. An entirely clean file prints nothing.

The checker validates the exact header, UTF-8, line endings, CSV row shape and quoting, allowed words, year, period and place ID formats, keys, names, period order, numeric formats, index presence, base periods, gaps and series endpoints. It checks layout and the file's own written rules only. It does not check whether an index value is right, recompute an index, or seasonally adjust anything. It gives no valuation, forecast or investment advice.

| Code | Severity | Meaning |
|---|---|---|
| short-row, long-row | error | A row has fewer or more than 12 fields. |
| bad-quote | error | CSV quoting is invalid. |
| bad-type, bad-flavor, bad-frequency, bad-level | error | A category is outside the allowed words. |
| bad-year, bad-period, bad-place-id | error | A year, period or place ID has an invalid format. |
| monthly-scope | error | A monthly row falls outside the expected category scope. |
| duplicate-key | error | A key already appeared. |
| name-conflict | error | A place ID has a different name from its first occurrence. |
| period-order | error | A period is not later than the last accepted period in its series. |
| bad-number | error | An index or standard error has an invalid number format. |
| blank-index | error | The unadjusted index is blank without a suppression note. |
| suppressed | info | The unadjusted index is blank with a suppression note. |
| sa-presence | warning | The adjusted index is unexpectedly empty or filled. |
| rstderr-scope | warning | A standard error is filled outside expanded data. |
| no-base-rule | info | No base period rule is known for the series. |
| base-missing | info | The expected base period row is absent. |
| base-not-100 | error | A valid base-period value differs from 100.00. |
| period-gap | warning | Consecutive accepted rows have missing periods between them. |
| stale-series | warning | A series ends before the latest accepted period at its frequency. |
| undocumented-type | info | Counts rows with the undocumented manufactured type. |
| tab-note | info | Counts notes consisting of one tab. |
| note-text | info | Counts each other nonempty note text. |

Index values require unsigned decimal text with exactly two decimal places, no leading zero except before the decimal point, and a value above zero. Standard errors use the same grammar and may equal zero. Place IDs must match `USA` or `DV_` followed by two or three uppercase letters for the national or division level, two uppercase letters for states, five digits for metros, and `PR` for Puerto Rico. These number and ID allowlists are this tool's sanity rules, not FHFA rules.

Base checks use period 1 of the year below, for each listed column. Developmental series skip base checks. Other combinations have no known base rule.

| Type | Flavor | Level | Year | Columns |
|---|---|---|---|---|
| traditional | purchase-only or expanded-data | any | 1991 | index_nsa, index_sa |
| distress-free | purchase-only | any | 1991 | index_nsa, index_sa |
| traditional | all-transactions | USA or Census Division, State | 1980 | index_nsa |
| traditional | all-transactions | MSA | 1995 | index_nsa |
| non-metro | all-transactions | any | 1995 | index_nsa |
| manufactured | all-transactions or purchase-only | any | 2000 | index_nsa |

Observations from the file on December 1–3, 2026: it had 12 columns while the data dictionary listed 10; `rstderr` and `note` were undocumented. It had about 187,000 rows while the dictionary said over 90,000. `manufactured` was absent from the dictionary's four type words. Many expanded-data rows had a single tab as their note. Some metro all-transactions series had missing quarters and no base-period row.

Monthly and quarterly purchase-only US series are different estimates. After rebasing a three-month average of the monthly series to 1991 Q1, they still differ by up to 6.63 index points. Include frequency in series keys and never join or average across it.

Sources:

- https://www.fhfa.gov/data/hpi/datasets
- https://www.fhfa.gov/hpi/download/monthly/hpi_master.csv
- https://www.fhfa.gov/document/d/hpi/hpi_dictionary.xlsx

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/hpi-master-check/issues) or start a [discussion](https://github.com/bde-labs/hpi-master-check/discussions). Run `bash check` from the repository root to verify all tests offline.
