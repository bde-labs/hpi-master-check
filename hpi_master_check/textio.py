import csv
import re
from typing import List, Optional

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
