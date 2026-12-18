"""F21 -- increment 0: name normalisation + trim-cost notice, through the
real presenter / window path."""
from __future__ import annotations


def test_mixed_case_parts_csv_nests_as_one_group(journey, parts_csv_factory, collector):
    journey.load_parts(parts_csv_factory(rows=[
        [2, 3000, "C1", "HEA240", "S275JR"],
        [2, 3000, "C2", "hea240", "s275jr"],
        [2, 3000, "C3", "HEA 240", "S275JR"],
        [2, 3000, "C4", " Hea240 ", "S275jr"],
    ]))
    journey.auto_stock()
    # one seeded stock family, not four
    assert {(s.profile, s.material) for s in journey.presenter._market_stock} == {("HEA240", "S275JR")}
    journey.calculate()
    result = journey.presenter._last_result
    assert [(p.profile, p.material) for p in result.profiles] == [("HEA240", "S275JR")]
    assert sum(len(b.cuts) for b in result.profiles[0].bars) == 8
    # purchase tab: one profile, rows merged per length
    from tekla_nest.services.bar_aggregation import aggregate_purchase
    rows = aggregate_purchase(result)
    assert {r.profile for r in rows} == {"HEA240"}
    assert len({(r.length, r.source) for r in rows}) == len(rows)
    assert journey.purchase_row_count() >= 1
    assert collector.errors == []


def test_trim_notice_reaches_status_bar_async(journey, parts_csv_factory, stock_csv_factory, qtbot, window):
    from tekla_nest.models import StockEntry

    journey.load_parts(parts_csv_factory(rows=[[1, 12090, "C1", "HEA240", "S275JR"]]))
    journey.presenter._market_stock = [
        StockEntry(5, 12100, 0, "HEA240", "S275JR"),
        StockEntry(5, 14100, 0, "HEA240", "S275JR"),
    ]
    journey.presenter.set_end_trim(True)
    journey.calculate_async(qtbot, timeout_ms=10000)
    msg = window._status.message or ""
    assert "+2.0 m" in msg
