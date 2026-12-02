"""Reproduce the archived pandas numeric CSV conversion across CPU/compiler builds.

The archive's pandas 2.3.3 parser contracts ``number * 10 + digit`` into FMA.
Windows builds can round multiplication and addition separately. Those ULPs
change hashes and fitted leaf values. We reproduce the archived arithmetic,
not round the data or relax a registered digest. See tokenizer.c in pandas
v2.3.3, precise_xstrtod, and the hash/example regression tests.
"""
import math
import re
from pathlib import Path

import pandas as pd

from app.backend.contracts import HistoricalFeatures
from app.backend.model_loaders.verified_registry import INTEGER_FEATURES

_NUMBER = re.compile(r'([+-]?)([0-9]+)(?:\.([0-9]*))?(?:[eE]([+-]?[0-9]+))?\Z')


def archive_float(text):
    """Archived 17-digit accumulator with one rounding per multiply-add.

    Every accumulator is an integer-valued float. Integer arithmetic supplies
    the exact multiply-add before conversion to binary64; no native FMA or
    platform-specific long-double library is needed. This is a CSV converter,
    never a transformation of client prediction requests.
    """
    match = _NUMBER.fullmatch(text.strip())
    if match is None:
        raise ValueError('Archive numeric CSV token is missing or invalid')
    sign, whole, fraction, exponent = match.groups()
    fraction = fraction or ''
    digits = (whole + fraction)[:17]
    # All prefixes of <=15 decimal digits are exactly representable; only
    # the last two accumulator steps can need binary64 rounding.
    number = float(int(digits[:16]))
    if len(digits) == 17:
        number = float(int(number) * 10 + int(digits[-1]))
    power = int(exponent or 0) + max(len(whole)-17, 0) - min(len(fraction), max(17-len(whole), 0))
    if not -308 <= power <= 308:
        raise ValueError('Archive numeric CSV exponent is outside supported finite range')
    number = number / float('1e'+str(-power)) if power <= 0 else number * float('1e'+str(power))
    number = -number if sign == '-' else number
    if not math.isfinite(number):
        raise ValueError('Archive numeric CSV token is not finite')
    return number


def _integer(text):
    number = archive_float(text)
    if not number.is_integer():
        raise ValueError('Archive integer feature has a fractional value')
    return int(number)


def read_phase5_csv(path: Path, *, nrows=None):
    """Read original numeric features/target with explicitly portable conversion."""
    names = [*HistoricalFeatures.model_fields, 'target_daily_yield']
    converters = {n: _integer if n in INTEGER_FEATURES else archive_float for n in names}
    return pd.read_csv(path, nrows=nrows, converters=converters)
