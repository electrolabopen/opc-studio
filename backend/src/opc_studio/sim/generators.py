"""Value generators of simulated variables.

Periodic generators (sine, ramp, step) are functions of the time since the server
started, so every update lands on the curve whatever the update interval. Counter and
toggle advance one step per update; random draws a new value per update.
"""

from __future__ import annotations

import math
import random
from typing import Any

from ..datatypes import INT_RANGES, variant_type
from ..models.addressspace import SimSpec


class Generator:
    def __init__(self, spec: SimSpec, data_type: str, rng: random.Random | None = None) -> None:
        self.spec = spec
        self.data_type = data_type
        self._rng = rng or random.Random()
        self._counter: float | None = None
        self._toggle = False
        self.next_due = 0.0

    def due(self, now: float) -> bool:
        return now >= self.next_due

    def sample(self, t: float) -> Any:
        """The value at ``t`` seconds since the start, cast to the variable's type."""
        spec = self.spec
        step = spec.interval_ms / 1000
        self.next_due += step
        if self.next_due <= t:  # late (first sample, or the loop stalled): no burst
            self.next_due = t + step
        return cast(self.raw(t), self.data_type)

    def raw(self, t: float) -> float:
        spec = self.spec
        if spec.kind == "sine":
            return spec.offset + spec.amplitude * math.sin(2 * math.pi * t / spec.period_s)
        if spec.kind == "ramp":
            return spec.min + (spec.max - spec.min) * ((t % spec.period_s) / spec.period_s)
        if spec.kind == "step":
            return spec.min if (t % spec.period_s) < spec.period_s / 2 else spec.max
        if spec.kind == "random":
            if self.data_type == "Boolean":
                return float(self._rng.random() < 0.5)
            return self._rng.uniform(spec.min, spec.max)
        if spec.kind == "counter":
            if self._counter is None:
                self._counter = spec.min
            else:
                self._counter += spec.step
                if self._counter > spec.max:
                    self._counter = spec.min
            return self._counter
        # toggle
        value = float(self._toggle)
        self._toggle = not self._toggle
        return value


def cast(x: float, data_type: str) -> Any:
    """A generated number as a value of ``data_type``: integers rounded and clamped to
    their range, Booleans true from 0.5 up (so step and random give true/false)."""
    if data_type == "Boolean":
        return x >= 0.5
    if data_type in ("Float", "Double"):
        return float(x)
    lo, hi = INT_RANGES[variant_type(data_type)]
    return int(min(max(round(x), lo), hi))
