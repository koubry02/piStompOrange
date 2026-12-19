"""Small stand-in for the `unicategories` package (its sdist no longer installs on Python 3.13).

browsepy, the pedal's file manager, only needs `categories[name]` (code point ranges of a Unicode
category, one or two letters) and `RangeGroup` (ranges that can be added together), built from
Python's own unicodedata in one pass.
"""
import sys
import unicodedata

__all__ = ["RangeGroup", "categories", "merge"]


class RangeGroup(tuple):
    """Sorted, merged (start, end) pairs, end exclusive. Adding two groups joins them."""

    def __new__(cls, ranges=()):
        return tuple.__new__(cls, merge(ranges))

    def __add__(self, other):
        return RangeGroup(tuple(self) + tuple(other))

    def __contains__(self, char):
        code = ord(char) if isinstance(char, str) else char
        return any(start <= code < end for start, end in self)

    def characters(self):
        for start, end in self:
            for code in range(start, end):
                yield chr(code)


def merge(ranges):
    out = []
    for start, end in sorted(ranges):
        if out and start <= out[-1][1]:
            if end > out[-1][1]:
                out[-1] = (out[-1][0], end)
        else:
            out.append((start, end))
    return out


def _build():
    found = {}
    current, start = None, 0
    for code in range(sys.maxunicode + 2):
        cat = unicodedata.category(chr(code)) if code <= sys.maxunicode else None
        if cat != current:
            if current is not None:
                found.setdefault(current, []).append((start, code))
            current, start = cat, code
    result = {}
    for cat, ranges in found.items():
        result[cat] = RangeGroup(ranges)
        result[cat[0]] = result.get(cat[0], RangeGroup()) + ranges
    return result


categories = _build()
