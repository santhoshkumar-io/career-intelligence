import pytest
from pydantic import ValidationError

from core.models import JobEntry


def entry(start: str, end: str) -> JobEntry:
    return JobEntry(title="Analyst", company="Acme", start=start, end=end, summary="Did things.")


@pytest.mark.parametrize(
    "start,end", [("2019-06", "2021-12"), ("2019", "2020"), ("2022-01", "present")]
)
def test_good_dates(start, end):
    assert entry(start, end).start == start


def test_present_any_case_becomes_present():
    assert entry("2022-01", "Present").end == "present"


@pytest.mark.parametrize("bad", ["June 2019", "2019-13", "19-06", "2019/06", ""])
def test_bad_start_dates_are_refused(bad):
    with pytest.raises(ValidationError):
        entry(bad, "present")


@pytest.mark.parametrize("bad", ["now", "current", "Dec 2021"])
def test_bad_end_dates_are_refused(bad):
    with pytest.raises(ValidationError):
        entry("2019-01", bad)
