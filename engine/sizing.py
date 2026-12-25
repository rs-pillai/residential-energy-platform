"""Inclusive equipment size axes and explicit, user-supplied linear prices."""

from decimal import Decimal
from typing import Self

from pydantic import Field, model_validator

from engine.balance import Inputs
from engine.finance import Cost

MAX_COMBINATIONS = 10_000


class CapacityRange(Inputs):
    minimum: float = Field(ge=0, le=1000)
    maximum: float = Field(gt=0, le=1000)
    step: float = Field(gt=0, le=1000)
    fixed: Cost = 0
    rate: Cost | None = None  # a draft can be previewed and saved before pricing

    @model_validator(mode="after")
    def validate_bounds(self) -> Self:
        if self.maximum < self.minimum:
            raise ValueError("Maximum capacity must be at least the minimum.")
        if self.rate is not None and self.price(self.maximum) > 1e9:
            raise ValueError("Maximum equipment price exceeds one billion.")
        return self

    def price(self, size: float) -> float:
        if self.rate is None:
            raise ValueError("Enter a unit price. Use zero explicitly for fixed-price equipment.")
        return float(Decimal(str(self.fixed)) + Decimal(str(size)) * Decimal(str(self.rate)))

    def sizes(self) -> tuple[float, ...]:
        """Include the upper endpoint even on a short final step. Zero is a separate baseline."""
        lo, hi, step = (Decimal(str(v)) for v in (self.minimum, self.maximum, self.step))
        if hi - lo > MAX_COMBINATIONS * step:
            raise ValueError("Too many capacities. Increase the size step.")
        count = int((hi - lo) // step)
        sizes = [float(lo + i*step) for i in range(int(lo == 0), count + 1)]
        if not sizes or sizes[-1] != self.maximum:
            sizes.append(self.maximum)
        if len(set(sizes)) != len(sizes):
            raise ValueError("Choose a larger step to give distinct sizes.")
        return tuple(sizes)


class CapacityGrid(Inputs):
    pv: CapacityRange
    battery: CapacityRange | None = None

    @model_validator(mode="after")
    def bounded(self) -> Self:
        count = len(self.pv.sizes()) * (1 + (len(self.battery.sizes()) if self.battery else 0))
        if count > MAX_COMBINATIONS:
            raise ValueError(f"{count:,} designs exceed the {MAX_COMBINATIONS:,} limit. Increase the step.")
        return self
