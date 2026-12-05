from typing import List, Optional, Tuple
from .errors import InputError
from .rules import HEADER
from .textio import parse_line, split_lines


def parse_master_text(text: str) -> List[Tuple[int, Optional[List[str]]]]:
    lines = split_lines(text)
    if not lines or lines[0] != ','.join(HEADER):
        raise InputError('invalid header')
    return [(n, parse_line(line)) for n, line in enumerate(lines[1:], 2)]
