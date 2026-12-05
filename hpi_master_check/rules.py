import re
from decimal import Decimal
from typing import Optional, Tuple

HEADER = ('hpi_type', 'hpi_flavor', 'frequency', 'level', 'place_name', 'place_id', 'yr', 'period', 'index_nsa', 'index_sa', 'rstderr', 'note')


def parse_index(text: str) -> Optional[Decimal]:
    if re.fullmatch(r'(0|[1-9][0-9]*)\.[0-9]{2}', text):
        value = Decimal(text)
        if value > 0:
            return value
    return None


def parse_rstderr(text: str) -> Optional[Decimal]:
    if re.fullmatch(r'(0|[1-9][0-9]*)\.[0-9]{2}', text):
        return Decimal(text)
    return None


def place_id_ok(level: str, place_id: str) -> bool:
    patterns = {'USA or Census Division': r'USA|DV_[A-Z]{2,3}', 'State': r'[A-Z]{2}', 'MSA': r'[0-9]{5}', 'Puerto Rico': r'PR'}
    return level in patterns and re.fullmatch(patterns[level], place_id) is not None


def base_rule(hpi_type: str, flavor: str, level: str) -> Optional[Tuple[int, Tuple[str, ...]]]:
    if (hpi_type, flavor) in (('traditional', 'purchase-only'), ('traditional', 'expanded-data'), ('distress-free', 'purchase-only')):
        return (1991, ('index_nsa', 'index_sa'))
    if (hpi_type, flavor) == ('traditional', 'all-transactions'):
        if level in ('USA or Census Division', 'State'):
            return (1980, ('index_nsa',))
        if level == 'MSA':
            return (1995, ('index_nsa',))
    if (hpi_type, flavor) == ('non-metro', 'all-transactions'):
        return (1995, ('index_nsa',))
    if hpi_type == 'manufactured' and flavor in ('all-transactions', 'purchase-only'):
        return (2000, ('index_nsa',))
    return None


def sa_expected(hpi_type: str, flavor: str) -> bool:
    return flavor != 'all-transactions' and hpi_type not in ('manufactured', 'non-metro')
