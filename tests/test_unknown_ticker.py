"""An unknown ticker is a config mistake, not a traceback.

edgartools raises CompanyNotFoundError from deep inside the fetch; letting it escape printed a
raw traceback at the user, with nothing naming the option that caused it. The class is matched
by name because edgartools moved its exception module between releases (it is `edgar.exceptions`
on recent versions and absent on the supported floor, 5.42).
"""
from __future__ import annotations

import pytest

from trail.config import ConfigError
from trail.source import LoadRequest
from trail_edgar.source import EdgarSource


class CompanyNotFoundError(Exception):
    """Stand-in for edgartools' own, which lives in a different module per release."""


def _raising(exc: Exception):
    def boom(ticker, *a, **k):
        raise exc
    return boom


def test_unknown_ticker_raises_a_coded_config_error(monkeypatch):
    monkeypatch.setattr("edgar.Company", _raising(CompanyNotFoundError("not found: 'ZZZZZZZ'")))
    src = EdgarSource({"identity": "Trail Test test@example.com", "tickers": ["ZZZZZZZ"]})

    with pytest.raises(ConfigError) as e:
        src.load(LoadRequest(fields=frozenset({"edgar.revenue"})))
    assert "E-EDGAR-TICKER" in str(e.value)
    assert "ZZZZZZZ" in str(e.value)


def test_subclasses_are_matched_too(monkeypatch):
    class Narrower(CompanyNotFoundError):
        pass

    monkeypatch.setattr("edgar.Company", _raising(Narrower("nope")))
    src = EdgarSource({"identity": "Trail Test test@example.com", "tickers": ["ZZZZZZZ"]})
    with pytest.raises(ConfigError):
        src.load(LoadRequest(fields=frozenset({"edgar.revenue"})))


def test_other_fetch_failures_still_propagate(monkeypatch):
    monkeypatch.setattr("edgar.Company", _raising(TimeoutError("network down")))
    src = EdgarSource({"identity": "Trail Test test@example.com", "tickers": ["AAPL"]})
    with pytest.raises(TimeoutError):
        src.load(LoadRequest(fields=frozenset({"edgar.revenue"})))
