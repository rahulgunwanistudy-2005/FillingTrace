import pytest

from filingtrace.values import parse_cell


@pytest.mark.parametrize(
    "raw,status,value,sign",
    [
        ("4,673", "reported", 4673, "none"),
        ("$ 3,926", "reported", 3926, "none"),
        ("3,926 ", "reported", 3926, "none"),
        ("(277)", "reported", -277, "parentheses"),
        ("-277", "reported", -277, "minus"),
        ("−277", "reported", -277, "minus"),
        ("+747", "reported", 747, "plus"),
        ("0", "zero", 0, "none"),
        ("—", "dash", 0, "none"),
        ("–", "dash", 0, "none"),
        ("-", "dash", 0, "none"),
        ("", "blank", None, "none"),
        ("  ", "blank", None, "none"),
        ("12.5", "unparseable", None, "none"),
        ("(277", "unparseable", None, "none"),
        ("-(277)", "unparseable", None, "none"),
        ("n/a", "unparseable", None, "none"),
        ("1,23", "unparseable", None, "none"),
    ],
)
def test_parse_cell(raw, status, value, sign):
    cv = parse_cell(raw)
    assert (cv.status, cv.value, cv.sign_source) == (status, value, sign)


def test_blank_dash_zero_are_distinct():
    assert len({parse_cell(x).status for x in ("", "—", "0")}) == 3
