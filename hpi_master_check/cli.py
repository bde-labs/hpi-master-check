import argparse
import sys
from typing import List
from .errors import InputError
from .evaluate import evaluate
from .master import parse_master_text
from .textio import decode_utf8


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(prog='hpi_master_check', add_help=False)
    parser.add_argument('file')
    args = parser.parse_args(argv)
    try:
        with open(args.file, 'rb') as handle:
            rows = parse_master_text(decode_utf8(handle.read()))
        lines, status = evaluate(rows)
    except (InputError, OSError) as exc:
        print('input error: {}: {}'.format(args.file, exc), file=sys.stderr)
        return 2
    for line in lines:
        print(line)
    return status

def main_cli() -> int:
    return main(sys.argv[1:])
