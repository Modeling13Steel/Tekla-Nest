"""Increment 0 / B -- make the cost of 'Spare 100 mm / bar' visible: bars
bought at a longer length ONLY because of the trim."""
from __future__ import annotations

import pytest

from tekla_nest.models import BarResult, CutPiece, NestResult, OptimizationSummary, StockBar
from tekla_nest.services.nest_engine import NestEngine, trim_upsizes


def _stock(*lengths, source="Mercado", material="S275JR", qty=5):
    return [StockBar(ln, "HEA240", material, source, 0) for ln in lengths for _ in range(qty)]


def _bar(length, cuts, trim=100.0, source="Mercado", material="S275JR", kerf=0.0):
    return BarResult(length, "HEA240", material, source, cuts=list(cuts), kerf_used=kerf, end_trim=trim)


def test_client_case_12090_on_14100():
    count, extra = trim_upsizes([_bar(14100, [12090])], _stock(12100, 14100))
    assert (count, extra) == (1, 2000.0)


def test_not_flagged_when_shorter_bar_fits_even_with_trim():
    # 11000 + 100 fits 12100: trim was not the reason for 14100
    assert trim_upsizes([_bar(14100, [11000])], _stock(12100, 14100)) == (0, 0.0)


def test_not_flagged_without_trim_or_for_client_bars():
    assert trim_upsizes([_bar(14100, [12090], trim=0.0)], _stock(12100, 14100)) == (0, 0.0)
    assert trim_upsizes([_bar(14100, [12090], trim=0.0, source="Cliente")], _stock(12100, 14100)) == (0, 0.0)


def test_only_same_source_and_material_lengths_count():
    other = _stock(12100, material="S355JR") + _stock(12100, source="Cliente") + _stock(14100)
    assert trim_upsizes([_bar(14100, [12090])], other) == (0, 0.0)


def test_kerf_counts_and_smallest_shorter_length_is_used():
    bar = _bar(16100, [6000, 6000], kerf=3.0)  # 12003 without trim
    count, extra = trim_upsizes([bar], _stock(12000, 12050, 14100, 16100))
    # 12050 fits 12003 without trim; 14100 would fit with trim -> not trim-caused
    assert count == 0
    count, extra = trim_upsizes([bar], _stock(12050, 12060, 16100))
    assert (count, extra) == (1, 16100 - 12050)


def test_material_compare_is_normalised():
    assert trim_upsizes([_bar(14100, [12090], material="s275jr")], _stock(12100, 14100)) == (1, 2000.0)


def test_engine_reports_upsize_on_profile_result():
    r = NestEngine(end_trim=100).optimize([CutPiece(12090, "A")], _stock(12100, 14100))
    assert [b.original_length for b in r.bars] == [14100]
    assert (r.trim_upsized_bars, r.trim_extra_mm) == (1, 2000.0)
    r0 = NestEngine().optimize([CutPiece(12090, "A")], _stock(12100, 14100))
    assert (r0.trim_upsized_bars, r0.trim_extra_mm) == (0, 0.0)


def test_summary_aggregates_across_profiles():
    e = NestEngine(end_trim=100)
    a = e.optimize([CutPiece(12090, "A")], _stock(12100, 14100))
    b = e.optimize([CutPiece(12090, "B"), CutPiece(12095, "C")], _stock(12100, 14100))
    s = OptimizationSummary.from_nest_result(NestResult(profiles=[a, b]))
    assert s.trim_upsized_bars == 3
    assert s.trim_extra_m == pytest.approx(6.0)


def test_presenter_emits_localized_notice(qtbot):
    from tekla_nest.models import PartEntry, StockEntry
    from tekla_nest.presenters.nest_presenter import NestPresenter

    pres = NestPresenter()
    notices: list[str] = []
    pres.notice.connect(notices.append)
    pres._parts = [PartEntry(3, 12090, "A", "HEA240", "S275JR")]
    pres._market_stock = [StockEntry(10, 12100, 0, "HEA240", "S275JR"),
                          StockEntry(10, 14100, 0, "HEA240", "S275JR")]
    pres.run_optimization()
    assert notices == []  # trim off -> no notice
    pres.set_end_trim(True)
    pres.run_optimization()
    assert len(notices) == 1 and "3" in notices[0] and "6.0" in notices[0]
