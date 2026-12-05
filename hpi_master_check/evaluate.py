import json
import re
from typing import Dict, List, Optional, Tuple
from . import rules

Row = Tuple[int, Optional[List[str]]]
SeriesKey = Tuple[str, str, str, str, str]
SeriesRow = Tuple[int, int, List[str]]


def label(index: int, frequency: str) -> str:
    steps = 12 if frequency == 'monthly' else 4
    year, period = divmod(index, steps)
    return '{:04d}-{:02d}'.format(year, period + 1) if frequency == 'monthly' else '{:04d} Q{}'.format(year, period + 1)


def evaluate(rows: List[Row]) -> Tuple[List[str], int]:
    output = []  # type: List[str]
    totals = {}  # type: Dict[str, int]
    status = 0
    keys = {}  # type: Dict[Tuple[str, ...], int]
    names = {}  # type: Dict[str, Tuple[str, int]]
    series = {}  # type: Dict[SeriesKey, List[SeriesRow]]
    latest = {}  # type: Dict[str, int]
    notes = {}  # type: Dict[str, Tuple[int, int]]
    manufactured = []  # type: List[int]
    tabs = []  # type: List[int]

    def emit(code: str, severity: str, line: int, message: str) -> None:
        nonlocal status
        output.append('{} {} line {}: {}'.format(code, severity, line, message))
        totals[code] = totals.get(code, 0) + 1
        if severity == 'error':
            status = 1

    for n, fields in rows:
        if fields is None:
            emit('bad-quote', 'error', n, 'quoting is not valid CSV')
            continue
        if len(fields) != 12:
            emit('short-row' if len(fields) < 12 else 'long-row', 'error', n, '{} fields; 12 expected'.format(len(fields)))
            continue
        kind, flavor, frequency, level, name, place, year, period, nsa, sa, stderr, note = fields
        if kind == 'manufactured':
            manufactured.append(n)
        ok = True
        checks = [
            (kind in ('traditional', 'developmental', 'distress-free', 'non-metro', 'manufactured'), 'bad-type', 'hpi_type is not traditional, developmental, distress-free, non-metro or manufactured'),
            (flavor in ('purchase-only', 'all-transactions', 'expanded-data'), 'bad-flavor', 'hpi_flavor is not purchase-only, all-transactions or expanded-data'),
            (frequency in ('monthly', 'quarterly'), 'bad-frequency', 'frequency is not monthly or quarterly'),
            (level in ('USA or Census Division', 'State', 'MSA', 'Puerto Rico'), 'bad-level', 'level is not USA or Census Division, State, MSA or Puerto Rico'),
            (re.fullmatch(r'[0-9]{4}', year) is not None, 'bad-year', 'yr is not a four-digit year'),
            (re.fullmatch(r'[1-4]' if frequency == 'quarterly' else r'[1-9]|1[0-2]', period) is not None, 'bad-period', 'period is not 1 to 12 (monthly) or 1 to 4 (quarterly)'),
            (level not in ('USA or Census Division', 'State', 'MSA', 'Puerto Rico') or rules.place_id_ok(level, place), 'bad-place-id', 'place_id does not fit level {}'.format(level)),
        ]
        for valid, code, message in checks:
            if not valid:
                emit(code, 'error', n, message)
                ok = False
        if ok:
            if frequency == 'monthly' and (kind, flavor, level) != ('traditional', 'purchase-only', 'USA or Census Division'):
                emit('monthly-scope', 'error', n, 'monthly rows exist only for traditional purchase-only USA or Census Division')
            skey = (kind, flavor, frequency, level, place)
            key = skey + (year, period)
            duplicate = key in keys
            if duplicate:
                emit('duplicate-key', 'error', n, 'same key as line {}'.format(keys[key]))
            else:
                keys[key] = n
            if place in names:
                if names[place][0] != name:
                    emit('name-conflict', 'error', n, 'place_id {} has a different place_name on line {}'.format(place, names[place][1]))
            else:
                names[place] = (name, n)
            if not duplicate:
                idx = int(year) * (12 if frequency == 'monthly' else 4) + int(period) - 1
                prior = series.get(skey, [])
                if prior and idx <= prior[-1][1]:
                    emit('period-order', 'error', n, '{} is not after line {} ({}) in the same series'.format(label(idx, frequency), prior[-1][0], label(prior[-1][1], frequency)))
                else:
                    series.setdefault(skey, []).append((n, idx, fields))
                    latest[frequency] = max(latest.get(frequency, idx), idx)
        for column, value, parser in (('index_nsa', nsa, rules.parse_index), ('index_sa', sa, rules.parse_index), ('rstderr', stderr, rules.parse_rstderr)):
            if value and parser(value) is None:
                description = 'a number of 0 or more' if column == 'rstderr' else 'a number above 0'
                emit('bad-number', 'error', n, '{} is not {} with two decimals'.format(column, description))
        if not nsa:
            if note.startswith('Note: Index value suppressed'):
                emit('suppressed', 'info', n, 'index_nsa is blank and the note says the value is suppressed')
            else:
                emit('blank-index', 'error', n, 'index_nsa is blank and the note does not say the value is suppressed')
        if ok:
            expected = rules.sa_expected(kind, flavor)
            if expected and nsa and not sa:
                emit('sa-presence', 'warning', n, 'index_sa is empty; this series has a seasonally adjusted value')
            elif not expected and sa:
                emit('sa-presence', 'warning', n, 'index_sa is filled; this series has no seasonally adjusted value')
        if stderr and flavor != 'expanded-data':
            emit('rstderr-scope', 'warning', n, 'rstderr is filled on a row that is not expanded-data')
        if note == '\t':
            tabs.append(n)
        elif note:
            first, count = notes.get(note, (n, 0))
            notes[note] = (first, count + 1)

    for skey, entries in series.items():
        kind, flavor, frequency, level, place = skey
        description = '/'.join(skey)
        if kind != 'developmental':
            base = rules.base_rule(kind, flavor, level)
            if base is None:
                emit('no-base-rule', 'info', entries[0][0], 'series {} has no known base period'.format(description))
            else:
                base_idx = base[0] * (12 if frequency == 'monthly' else 4)
                base_label = label(base_idx, frequency)
                base_row = next((entry for entry in entries if entry[1] == base_idx), None)
                if base_row is None:
                    emit('base-missing', 'info', entries[0][0], 'series {} has no row at base period {}'.format(description, base_label))
                else:
                    for column in base[1]:
                        value = base_row[2][rules.HEADER.index(column)]
                        parsed = rules.parse_index(value)
                        if parsed is not None and parsed != 100:
                            emit('base-not-100', 'error', base_row[0], '{} is {} at base period {}; 100.00 expected'.format(column, value, base_label))
        for previous, current in zip(entries, entries[1:]):
            difference = current[1] - previous[1]
            if difference > 1:
                emit('period-gap', 'warning', current[0], 'series {} has no row for {} (missing: {})'.format(description, label(previous[1] + 1, frequency), difference - 1))
        last = entries[-1]
        if last[1] < latest[frequency]:
            emit('stale-series', 'warning', last[0], 'series {} ends {}; latest {} period in the file is {}'.format(description, label(last[1], frequency), frequency, label(latest[frequency], frequency)))
    if manufactured:
        emit('undocumented-type', 'info', manufactured[0], 'hpi_type manufactured is not in the FHFA dictionary (rows: {})'.format(len(manufactured)))
    if tabs:
        emit('tab-note', 'info', tabs[0], 'note is a single tab (rows: {})'.format(len(tabs)))
    for note, (first, count) in notes.items():
        emit('note-text', 'info', first, 'note {} (rows: {})'.format(json.dumps(note), count))
    output.extend('total {}: {}'.format(code, totals[code]) for code in sorted(totals))
    return output, status
