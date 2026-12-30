"""Fail-closed preflight USD budget guard for LLM calls, retries, and failovers."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from threading import Lock
from typing import Dict


class BudgetError(Exception):
    """Base error for budget guard violations."""


class BudgetNotConfiguredError(BudgetError):
    """Raised when a cap is unset or <= 0 (fail closed)."""


class BudgetExceededError(BudgetError):
    """Raised when a reservation would exceed the remaining cap."""


@dataclass
class Reservation:
    reservation_id: str
    estimated_usd: Decimal
    provider: str
    status: str = "reserved"  # reserved | reconciled | released
    actual_usd: Decimal = Decimal("0")


@dataclass
class BudgetGuard:
    """Thread-safe preflight reservation & reconciliation guard using exact Decimal arithmetic."""

    cap_usd: Decimal
    spent_usd: Decimal = field(default_factory=lambda: Decimal("0"))
    reserved_usd: Decimal = field(default_factory=lambda: Decimal("0"))
    _reservations: Dict[str, Reservation] = field(default_factory=dict, repr=False)
    _lock: Lock = field(default_factory=Lock, repr=False)

    def _to_decimal(self, value: str | int | float | Decimal) -> Decimal:
        if isinstance(value, bool):
            raise ValueError(f"USD amount cannot be a boolean, got {value!r}")
        try:
            d = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValueError(f"Invalid USD amount: {value!r}") from exc
        if not d.is_finite() or d < 0:
            raise ValueError(f"USD amount must be finite and >= 0, got {value!r}")
        return d

    def _check_cap(self) -> Decimal:
        cap = self._to_decimal(self.cap_usd)
        if cap <= 0:
            raise BudgetNotConfiguredError(
                "Budget cap must be > 0 USD (fail-closed default refuses unlimited spend)."
            )
        return cap

    def reserve(self, estimated_usd: str | int | float | Decimal, provider: str = "unknown") -> str:
        """Reserve projected spend before dispatching an LLM call."""
        with self._lock:
            cap = self._check_cap()
            est = self._to_decimal(estimated_usd)
            projected = self.spent_usd + self.reserved_usd + est
            if projected > cap:
                raise BudgetExceededError(
                    f"Projected spend ${projected:.6f} exceeds cap ${cap:.6f} "
                    f"(spent=${self.spent_usd:.6f}, reserved=${self.reserved_usd:.6f}, est=${est:.6f})."
                )
            rid = f"res_{uuid.uuid4().hex[:12]}"
            self._reservations[rid] = Reservation(
                reservation_id=rid,
                estimated_usd=est,
                provider=provider,
            )
            self.reserved_usd += est
            return rid

    def reconcile(self, reservation_id: str, actual_usd: str | int | float | Decimal) -> dict:
        """Reconcile reported usage (including billed failures) and release the reservation."""
        with self._lock:
            res = self._reservations.get(reservation_id)
            if not res:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            if res.status != "reserved":
                raise BudgetError(f"Reservation {reservation_id} already {res.status}.")
            actual = self._to_decimal(actual_usd)
            self.reserved_usd -= res.estimated_usd
            self.spent_usd += actual
            res.actual_usd = actual
            res.status = "reconciled"
            return self._snapshot_locked()

    def release(self, reservation_id: str) -> dict:
        """Release a reservation for an unbilled failure before trying the next provider."""
        with self._lock:
            res = self._reservations.get(reservation_id)
            if not res:
                raise KeyError(f"Unknown reservation_id: {reservation_id}")
            if res.status != "reserved":
                raise BudgetError(f"Reservation {reservation_id} already {res.status}.")
            self.reserved_usd -= res.estimated_usd
            res.status = "released"
            return self._snapshot_locked()

    def status(self) -> dict:
        with self._lock:
            return self._snapshot_locked()

    def _snapshot_locked(self) -> dict:
        cap = self._to_decimal(self.cap_usd)
        remaining = max(Decimal("0"), cap - self.spent_usd - self.reserved_usd)
        return {
            "cap_usd": f"{cap:.6f}",
            "spent_usd": f"{self.spent_usd:.6f}",
            "reserved_usd": f"{self.reserved_usd:.6f}",
            "remaining_usd": f"{remaining:.6f}",
            "active_reservations": sum(1 for r in self._reservations.values() if r.status == "reserved"),
        }
