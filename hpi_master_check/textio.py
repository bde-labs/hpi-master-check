import csv
import re
from typing import Iterator, List, Optional, Tuple

from .errors import InputError


def decode_utf8(data: bytes) -> str:
    if data.startswith(b'\xef\xbb\xbf'):
        data = data[3:]
    try:
        return data.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise InputError('not valid UTF-8 at byte {}'.format(exc.start)) from exc


def split_lines(text: str) -> List[str]:
    if '\x00' in text:
        raise InputError('NUL character in input')
    if re.search(r'\r(?!\n)', text):
        raise InputError('bare carriage return in input')
    lines = text.replace('\r\n', '\n').split('\n')
    if lines[-1] == '':
        lines.pop()
    return lines


def parse_line(line: str) -> Optional[List[str]]:
    try:
        rows = list(csv.reader([line], strict=True))
    except csv.Error:
        return None
    return rows[0] if rows else []


def parse_records(lines: List[str], start_line: int = 2) -> List[Tuple[int, Optional[List[str]]]]:
    records = []  # type: List[Tuple[int, Optional[List[str]]]]
    index = 0
    total = len(lines)
    while index < total:
        pos = index

        def stream() -> Iterator[str]:
            nonlocal pos
            for offset in range(index, total):
                pos = offset + 1
                yield lines[offset] + '\n'

        reader = csv.reader(stream(), strict=True)
        while True:
            record_start = pos
            try:
                fields = next(reader)
            except csv.Error:
                records.append((start_line + record_start, None))
                index = record_start + 1
                break
            except StopIteration:
                index = total
                break
            records.append((start_line + record_start, fields))
    return records
