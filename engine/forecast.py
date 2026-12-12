"""Fill-rate forecasting from sensor readings.

A real deployment reads a fill sensor per bin once a day and knows which bins
the trucks emptied. That is all this forecaster is given. It learns, per bin and
per weekday, how many kilograms arrive, shrinks a quiet weekday towards the
bin's own average so a single unusual Tuesday cannot swing a plan, and turns the
result into "how many days until this bin is full".

The class is deliberately small and dependency-free: it is the part of Binwise
that a city could drop into its existing telemetry without changing trucks,
containers or the depot.
"""

from __future__ import annotations

PRIOR_STRENGTH = 2.5  # how many synthetic samples a weekday estimate leans on


class FillForecaster:
    def __init__(self, prior: dict[str, float] | None = None) -> None:
        self._sum_by_dow: dict[str, list[float]] = {}
        self._n_by_dow: dict[str, list[float]] = {}
        self._sum: dict[str, float] = {}
        self._n: dict[str, float] = {}
        self._prior = dict(prior or {})
        self._pending: dict[str, float] = {}
        self._errors: list[tuple[float, float]] = []

    # ------------------------------------------------------------------ learn
    def observe(self, bin_id: str, dow: int, kg: float) -> None:
        """Record one day of arrivals for a bin (weekday 0=Mon)."""
        sums = self._sum_by_dow.setdefault(bin_id, [0.0] * 7)
        counts = self._n_by_dow.setdefault(bin_id, [0.0] * 7)
        sums[dow] += kg
        counts[dow] += 1.0
        self._sum[bin_id] = self._sum.get(bin_id, 0.0) + kg
        self._n[bin_id] = self._n.get(bin_id, 0.0) + 1.0

        predicted = self._pending.get(bin_id)
        if predicted is not None and kg > 0:
            self._errors.append((predicted, kg))
        self._pending[bin_id] = self.rate(bin_id, (dow + 1) % 7)

    # ------------------------------------------------------------------ query
    def mean_rate(self, bin_id: str) -> float:
        n = self._n.get(bin_id, 0.0)
        if n == 0:
            return self._prior.get(bin_id, 1.0)
        return self._sum[bin_id] / n

    def rate(self, bin_id: str, dow: int) -> float:
        """Predicted kg arriving in a bin on a given weekday."""
        sums = self._sum_by_dow.get(bin_id)
        counts = self._n_by_dow.get(bin_id)
        base = self.mean_rate(bin_id)
        if not sums or not counts or counts[dow] == 0:
            return base
        return (sums[dow] + PRIOR_STRENGTH * base) / (counts[dow] + PRIOR_STRENGTH)

    def end_of_day_mass(self, bin_id: str, mass: float, dow: int) -> float:
        return mass + self.rate(bin_id, dow)

    def fill_after(
        self, bin_id: str, mass: float, capacity: float, dow: int, days_ahead: int
    ) -> float:
        """Predicted fill ratio after ``days_ahead`` days without a pickup."""
        total = mass
        for i in range(days_ahead):
            total += self.rate(bin_id, (dow + i) % 7)
        return total / capacity if capacity else 0.0

    def days_to_full(
        self,
        bin_id: str,
        mass: float,
        capacity: float,
        dow: int,
        horizon: int = 10,
    ) -> float:
        """Days (float, 0 = already full) until the bin reaches capacity."""
        if capacity <= 0:
            return float(horizon)
        if mass >= capacity:
            return 0.0
        acc = mass
        for i in range(horizon):
            r = self.rate(bin_id, (dow + i) % 7)
            if r <= 0.0:
                continue
            if acc + r >= capacity:
                return i + (capacity - acc) / r
            acc += r
        return float(horizon)

    # ------------------------------------------------------------------- score
    @property
    def wape(self) -> float:
        """Weighted absolute percentage error of one-day-ahead rate forecasts."""
        if not self._errors:
            return 0.0
        num = sum(abs(p - a) for p, a in self._errors)
        den = sum(a for _, a in self._errors)
        return num / den if den else 0.0

    @property
    def sample_count(self) -> int:
        return len(self._errors)
