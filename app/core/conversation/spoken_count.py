"""Bounded positive numbers shared by duration and headcount checks."""
import re

_SMALL = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen " \
         "fifteen sixteen seventeen eighteen nineteen"
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety"
_VALUES = {word: n for n, word in enumerate(_SMALL.split(), 1)}
_VALUES.update({word: 10 * n for n, word in enumerate(_TENS.split(), 2)})
_ONES = "|".join(_SMALL.split()[:9])
COUNT = (rf"(?:[1-9]\d{{0,8}}|{'|'.join(_SMALL.split())}|"
          rf"(?:{'|'.join(_TENS.split())})(?:[ -](?:{_ONES}))?)")


def count_value(raw):
    if raw.isdecimal():
        return int(raw)
    return sum(_VALUES[word] for word in re.split("[ -]", raw.casefold()))
