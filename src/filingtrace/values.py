"""Source-aware parsing of a single published table cell.

The rule set is deliberately small and explicit, because the four "empty-ish" cases mean
different things in a filing and must never be collapsed into zero:

==========  ==========================  ===========  =====================================
Status      Source appearance           value        Arithmetic treatment
==========  ==========================  ===========  =====================================
reported    ``1,234`` / ``(277)``        int          used as published (sign included)
zero        ``0``                        0            used; an explicit published zero
dash        ``—`` ``–`` ``-``            0            used as nil; flagged "dash" in evidence
blank       empty cell                   None         not used; dependent checks INCOMPLETE
missing     row absent from the table    None         not used; dependent checks INCOMPLETE
unparseable anything else                None         not used; extraction diagnostic raised
==========  ==========================  ===========  =====================================

Signs: parentheses or a leading minus (ASCII ``-``, U+2212, en dash) mean negative; a leading
``+`` is an explicit positive. Currency markers (``$``) and thousands separators are dropped.
Whole-number tables only: a decimal in a whole-number table is reported as ``unparseable``
so that a units/precision drift cannot silently pass.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DASHES = {"—", "–", "-", "−", "--", "——"}
_WS = re.compile(r"[\s   ]+")
_NUM = re.compile(r"^(?P<sign>[+\-−–])?(?P<paren>\()?(?P<digits>\d{1,3}(?:,\d{3})+|\d+)(?P<close>\))?$")


@dataclass(frozen=True)
class CellValue:
    status: str  # reported | zero | dash | blank | unparseable
    value: int | None
    raw: str
    sign_source: str  # none | parentheses | minus | plus

    @property
    def usable(self) -> bool:
        return self.value is not None


def normalize_text(text: str) -> str:
    return _WS.sub(" ", text).strip()


def parse_cell(raw: str) -> CellValue:
    text = normalize_text(raw)
    compact = text.replace("$", "").replace(" ", "")
    if compact == "":
        return CellValue("blank", None, text, "none")
    if compact in DASHES:
        return CellValue("dash", 0, text, "none")
    m = _NUM.match(compact)
    if not m:
        return CellValue("unparseable", None, text, "none")
    paren = bool(m.group("paren"))
    close = bool(m.group("close"))
    if paren != close:
        return CellValue("unparseable", None, text, "none")
    sign = m.group("sign")
    if paren and sign:
        return CellValue("unparseable", None, text, "none")
    magnitude = int(m.group("digits").replace(",", ""))
    if paren:
        value, src = -magnitude, "parentheses"
    elif sign in {"-", "−", "–"}:
        value, src = -magnitude, "minus"
    elif sign == "+":
        value, src = magnitude, "plus"
    else:
        value, src = magnitude, "none"
    status = "zero" if magnitude == 0 else "reported"
    return CellValue(status, value, text, src)
