import random

import pytest

from opc_studio.models.addressspace import SimSpec
from opc_studio.sim.generators import Generator, cast


def gen(data_type: str = "Double", **kw: object) -> Generator:
    return Generator(SimSpec(**kw), data_type, rng=random.Random(1))  # type: ignore[arg-type]


def test_sine() -> None:
    g = gen(kind="sine", offset=45, amplitude=5, period_s=60)
    assert g.raw(0) == pytest.approx(45)
    assert g.raw(15) == pytest.approx(50)  # a quarter period: the crest
    assert g.raw(45) == pytest.approx(40)


def test_ramp_and_step() -> None:
    ramp = gen(kind="ramp", min=0, max=100, period_s=120)
    assert [ramp.raw(t) for t in (0, 30, 60, 119.9999, 120)] == pytest.approx(
        [0, 25, 50, 100, 0], abs=1e-3
    )
    step = gen(kind="step", min=2, max=8, period_s=10)
    assert [step.raw(t) for t in (0, 4.9, 5, 9.9, 10)] == [2, 2, 8, 8, 2]


def test_counter_wraps_and_toggle_alternates() -> None:
    counter = gen("UInt16", kind="counter", min=1, max=3, step=1)
    assert [counter.raw(0) for _ in range(5)] == [1, 2, 3, 1, 2]
    toggle = gen("Boolean", kind="toggle")
    assert [cast(toggle.raw(0), "Boolean") for _ in range(4)] == [False, True, False, True]


def test_random_stays_in_range() -> None:
    g = gen(kind="random", min=2, max=3)
    assert all(2 <= g.raw(0) <= 3 for _ in range(200))
    b = gen("Boolean", kind="random")
    assert {cast(b.raw(0), "Boolean") for _ in range(50)} == {True, False}


def test_cast() -> None:
    assert cast(1.6, "Int16") == 2
    assert cast(-40000, "Int16") == -32768
    assert cast(-3, "UInt32") == 0
    assert cast(0.5, "Boolean") is True
    assert cast(0.49, "Boolean") is False
    assert cast(3, "Float") == 3.0


def test_due_follows_interval() -> None:
    g = gen(kind="sine", interval_ms=500)
    assert g.due(0)
    g.sample(0)
    assert not g.due(0.4)
    assert g.due(0.5)
    g.sample(0.5)
    # After a long pause the next update is not crammed into a burst.
    g.sample(10)
    assert not g.due(10.4)
