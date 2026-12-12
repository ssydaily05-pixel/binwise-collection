"""Deterministic pseudo-random numbers.

SciPy/numpy versions differ between releases, so the engine carries its own
xorshift64* generator and Box-Muller transform. Every scenario is therefore
bit-for-bit reproducible from a single integer seed, which is what lets the
tests assert exact totals and lets two policies be compared on identical days.
"""

from __future__ import annotations

import math

_MASK = (1 << 64) - 1


class Rng:
    """xorshift64* generator with a normal and a Poisson sampler."""

    def __init__(self, seed: int) -> None:
        seed &= _MASK
        self._state = seed or 0x9E3779B97F4A7C15
        self._spare: float | None = None

    def next_u64(self) -> int:
        x = self._state
        x ^= (x >> 12) & _MASK
        x ^= (x << 25) & _MASK
        x ^= (x >> 27) & _MASK
        self._state = x & _MASK
        return (self._state * 0x2545F4914F6CDD1D) & _MASK

    def random(self) -> float:
        """Uniform float in [0, 1)."""
        return (self.next_u64() >> 11) * (1.0 / (1 << 53))

    def uniform(self, low: float, high: float) -> float:
        return low + (high - low) * self.random()

    def randint(self, low: int, high: int) -> int:
        """Inclusive integer range."""
        return low + int(self.random() * (high - low + 1))

    def gauss(self, mean: float = 0.0, sigma: float = 1.0) -> float:
        if self._spare is not None:
            value = self._spare
            self._spare = None
            return mean + sigma * value
        u1 = max(self.random(), 1e-12)
        u2 = self.random()
        radius = math.sqrt(-2.0 * math.log(u1))
        self._spare = radius * math.sin(2.0 * math.pi * u2)
        return mean + sigma * radius * math.cos(2.0 * math.pi * u2)

    def poisson(self, lam: float) -> int:
        """Poisson draw. Knuth for small means, normal approximation above 30."""
        if lam <= 0:
            return 0
        if lam > 30:
            return max(0, int(round(self.gauss(lam, math.sqrt(lam)))))
        limit = math.exp(-lam)
        k = 0
        p = 1.0
        while True:
            p *= self.random()
            if p <= limit:
                return k
            k += 1

    def choice(self, items):
        return items[int(self.random() * len(items)) % len(items)]
