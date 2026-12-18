"""Increment 0 / A -- profile & material names that differ only by case or
whitespace are ONE group, everywhere (grouping, stock matching, purchase
aggregation, export scope)."""
from __future__ import annotations

import pytest

from tekla_nest.models import BarResult, NestResult, PartEntry, ProfileResult, StockEntry
from tekla_nest.models.naming import canonical_name
from tekla_nest.presenters.nest_presenter import NestPresenter
from tekla_nest.services.bar_aggregation import aggregate_purchase, filter_profiles
from tekla_nest.services.nest_engine import NestEngine


@pytest.mark.parametrize("raw", ["HEA240", "hea240", "HEA 240", " HEA240 ", "hea\t240", "HEA\u00a0240"])
def test_canonical_profile(raw):
    assert canonical_name(raw) == "HEA240"


@pytest.mark.parametrize(
    ("raw", "want"),
    [("chs114.3*4", "CHS114.3*4"), ("PL 10*200", "PL10*200"), ("rhs100x50x5", "RHS100X50X5"),
     ("s275jr", "S275JR"), ("", ""), (None, ""), ("   ", "")],
)
def test_canonical_keeps_separators_and_handles_empty(raw, want):
    assert canonical_name(raw) == want


def _parts():
    return [
        PartEntry(1, 3000, "A", "HEA240", "S275JR"),
        PartEntry(1, 3000, "B", "hea240", "s275jr"),
        PartEntry(1, 3000, "C", "HEA 240", "S275JR"),
        PartEntry(1, 3000, "D", " HEA240 ", "S275JR "),
    ]


def test_case_and_space_variants_nest_as_one_group():
    stock = [StockEntry(10, 12000, 0, "Hea 240", "S275jr")]
    result = NestPresenter._compute_nest_result(_parts(), stock, [], NestEngine())
    assert [(p.profile, p.material) for p in result.profiles] == [("HEA240", "S275JR")]
    prof = result.profiles[0]
    assert not prof.unfit_pieces
    assert len(prof.bars) == 1  # 4 x 3000 share one 12 m bar


def test_stock_matching_ignores_case_and_whitespace():
    stock = [StockEntry(2, 6000, 0, " hea 240", "s275 jr")]
    bars = NestPresenter._build_stock_for("HEA240", "S275JR", [], stock, [])
    assert len(bars) == 2


def test_client_stock_priority_unchanged():
    client = [StockEntry(1, 6000, 0, "hea240", "s275jr")]
    market = [StockEntry(5, 6000, 0, "HEA240", "S275JR")]
    bars = NestPresenter._build_stock_for("HEA240", "S275JR", [], market, client)
    assert bars[0].source == "Cliente" and bars[0].priority == -1000


def test_purchase_rows_merge_variants():
    bar = lambda: BarResult(12000.0, "b", "S275JR", "Mercado")  # noqa: E731
    result = NestResult(profiles=[
        ProfileResult(profile="HEA240", material="S275JR", bars=[bar()]),
        ProfileResult(profile="hea 240", material="s275jr", bars=[bar()]),
    ])
    rows = aggregate_purchase(result)
    assert [(r.profile, r.material, r.count) for r in rows] == [("HEA240", "S275JR", 2)]


def test_scope_matches_any_spelling():
    result = NestResult(profiles=[ProfileResult(profile="HEA 240", material="s275jr")])
    assert len(filter_profiles(result, frozenset({("hea240", "s275jr")}))) == 1
    assert len(filter_profiles(result, frozenset({("HEA240", "S275JR")}))) == 1
