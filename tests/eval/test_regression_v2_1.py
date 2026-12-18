"""Cross-version gate: the engine must never buy more market steel, or leave
more pieces unfit, than v2.1 (tests/eval/legacy/engine_v2_1.py, the release
the client runs today) on the same parts and stock. Trim off, kerf 0 and 3;
every plan must be valid (each piece placed once, no overfill, stock
available).

Fast gate: small families + project fixtures (~2 s). Slow (-m eval_slow):
realistic medium jobs + big-mixed. Per-family saving table: add ``-s``.
"""
from __future__ import annotations

from collections import Counter, defaultdict

import pytest

from tekla_nest.config.app_config import get_config, load_config, reset_config
from tekla_nest.presenters.nest_presenter import NestPresenter
from tekla_nest.services.nest_engine import NestEngine
from tekla_nest.services.stock_rules import generate_default_stock
from tests.eval.legacy.engine_v2_1 import NestEngine as EngineV21
from tests.eval.nest_eval import MARKET, _check_group, make_instances, make_projects, make_realistic


def _run_both(insts):
    reset_config()
    load_config("config.yaml")
    cfg = get_config()
    out = []
    for inst in insts:
        groups = Counter()
        for p in inst.parts:
            groups[(p.profile, p.material)] += p.quantity
        market = generate_default_stock(sorted(groups))
        for s in market:  # effectively unlimited, as in nest_eval.run
            s.quantity = max(s.quantity, groups[(s.profile, s.material)])
        for kerf in (0.0, 3.0):
            new, old = (
                NestPresenter._compute_nest_result(
                    inst.parts, market, inst.client,
                    cls(kerf_width=kerf, scrap_threshold=cfg.scrap_threshold,
                        max_strategies=cfg.max_strategies))
                for cls in (NestEngine, EngineV21)
            )
            out.append((inst, kerf, market, new, old))
    reset_config()
    return out


def _buy(res):
    return sum(b.original_length for p in res.profiles for b in p.bars if b.source == MARKET)


def _unfit(res):
    return sum(len(p.unfit_pieces) for p in res.profiles)


def _assert_not_worse_and_valid(outcomes):
    worse = [(i.name, k, _buy(n), _buy(o)) for i, k, _, n, o in outcomes if _buy(n) > _buy(o) + 1e-6]
    assert not worse, f"buys more than v2.1: {worse}"
    worse = [(i.name, k, _unfit(n), _unfit(o)) for i, k, _, n, o in outcomes if _unfit(n) > _unfit(o)]
    assert not worse, f"more unfit than v2.1: {worse}"
    hard = []
    for inst, kerf, market, new, _ in outcomes:
        for prof in new.profiles:
            gparts = [p for p in inst.parts if (p.profile, p.material) == (prof.profile, prof.material)]
            pieces = [p.length for p in gparts for _ in range(p.quantity)]
            stock = NestPresenter._build_stock_for(prof.profile, prof.material, gparts,
                                                   market, inst.client)
            h, _ = _check_group(prof, pieces, Counter((b.length, b.source) for b in stock), kerf, 0.0)
            hard += [f"{inst.name} kerf={kerf}: {m}" for m in h]
    assert not hard, "\n".join(hard)
    tot = defaultdict(lambda: [0.0, 0.0, 0])
    for inst, _, _, new, old in outcomes:
        t = tot[inst.family]
        t[0] += _buy(new)
        t[1] += _buy(old)
        t[2] += 1
    print("\nfamily                      runs   v2.1 m    new m   saving")
    for fam, (n, o, c) in sorted(tot.items()):
        print(f"{fam:<26} {c:>5} {o / 1000:>8.1f} {n / 1000:>8.1f} {(o - n) / o * 100 if o else 0:>7.2f}%")


def test_not_worse_than_v2_1_small_and_projects():
    insts = [i for i in make_instances(10) if i.family != "big-mixed"] + make_projects()
    _assert_not_worse_and_valid(_run_both(insts))


@pytest.mark.eval_slow
def test_not_worse_than_v2_1_medium():
    insts = [i for i in make_instances(10) if i.family == "big-mixed"] + make_realistic("medium", 3)
    _assert_not_worse_and_valid(_run_both(insts))
