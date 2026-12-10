"""Requested years the fetch does not reach must be reported, not dropped in silence.

The driver asks edgartools for the N most-recent *fiscal* years derived from the `years`
window. A company whose fiscal year ends mid-calendar (MSFT: June) can have its N most-recent
fiscal years start after the requested window opens, so the early years come back with no rows
at all - previously indistinguishable from a company that simply had nothing to report.
"""
from __future__ import annotations

import warnings

import pytest

from trail.sources import PanelConformanceWarning
from trail.source import LoadRequest
from trail_edgar.periods import year_bounds
from trail_edgar.source import EdgarSource


@pytest.fixture
def wired(monkeypatch, statements):
    """An EdgarSource whose fetch returns the shared fixture statements (FY2023 + FY2024)."""
    def _wire(options: dict) -> EdgarSource:
        src = EdgarSource({"identity": "Trail Test test@example.com", **options})
        monkeypatch.setattr(
            EdgarSource, "_fetch_statements",
            lambda self, t, n, period="annual": (object(), statements))
        return src
    return _wire


def test_warns_for_years_the_fetch_did_not_reach(wired):
    src = wired({"tickers": ["AAA"], "years": [2020, 2024]})
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        panel = src.load(LoadRequest(fields=frozenset({"edgar.revenue"})))

    assert panel["time"].dt.year().unique().sort().to_list() == [2023, 2024]
    gaps = [w for w in caught if issubclass(w.category, PanelConformanceWarning)]
    assert len(gaps) == 1, [str(w.message) for w in caught]
    message = str(gaps[0].message)
    assert "W-EDGAR-PERIOD-GAP" in message
    assert "AAA" in message and "2020" in message


def test_no_warning_when_every_requested_year_arrives(wired):
    src = wired({"tickers": ["AAA"], "years": [2023, 2024]})
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        src.load(LoadRequest(fields=frozenset({"edgar.revenue"})))
    assert [w for w in caught if issubclass(w.category, PanelConformanceWarning)] == []


# ── the knob the warning points at ───────────────────────────────────────────────
def test_periods_option_raises_the_fetch_depth_above_the_window():
    # a 5-year window fetches 6 periods by default; `periods` lifts that floor so a
    # company whose fiscal years are offset still reaches the start of the window
    assert year_bounds({"years": [2020, 2024]}, None) == (6, (2020, 2024))
    assert year_bounds({"years": [2020, 2024], "periods": 10}, None) == (10, (2020, 2024))
    # it is a floor, never a cap
    assert year_bounds({"years": [2020, 2024], "periods": 2}, None) == (6, (2020, 2024))


# ── the message states the unit it actually counted ─────────────────────────────
def _gap_message(wired, options: dict, frequency: str | None) -> str:
    src = wired(options)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        src.load(LoadRequest(fields=frozenset({"edgar.revenue"}), frequency=frequency))
    gaps = [w for w in caught if "W-EDGAR-PERIOD-GAP" in str(w.message)]
    assert gaps, [str(w.message) for w in caught]
    return str(gaps[0].message)


def test_annual_gap_counts_fiscal_years(wired):
    msg = _gap_message(wired, {"tickers": ["AAA"], "years": [2020, 2024]}, None)
    assert "no annual data" in msg
    assert "6 most-recent fiscal years" in msg


def test_quarterly_gap_counts_quarters_not_fiscal_years(wired):
    # the driver multiplies the year count by 4 for 10-Q statements, so reporting that
    # number as "fiscal years" overstates the reach by a factor of four
    msg = _gap_message(wired, {"tickers": ["AAA"], "years": [2020, 2024]}, "quarterly")
    assert "fiscal years" not in msg, msg
    assert "24 most-recent quarters" in msg
    assert "no quarterly data" in msg
