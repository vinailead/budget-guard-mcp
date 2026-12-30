from __future__ import annotations

import unittest
from decimal import Decimal

from budget_guard import BudgetExceededError, BudgetGuard, BudgetNotConfiguredError


class TestBudgetGuard(unittest.TestCase):
    def test_fails_closed_when_cap_zero(self) -> None:
        guard = BudgetGuard(cap_usd=Decimal("0"))
        with self.assertRaises(BudgetNotConfiguredError):
            guard.reserve("0.01", provider="primary")

    def test_reserve_reconcile_and_release(self) -> None:
        guard = BudgetGuard(cap_usd=Decimal("1.00"))
        r1 = guard.reserve("0.60", provider="primary")
        with self.assertRaises(BudgetExceededError):
            guard.reserve("0.50", provider="fallback")

        # Unbilled failure releases reservation so fallback can run
        guard.release(r1)
        r2 = guard.reserve("0.50", provider="fallback")
        snap = guard.reconcile(r2, "0.25")
        self.assertEqual(snap["spent_usd"], "0.250000")
        self.assertEqual(snap["reserved_usd"], "0.000000")
        self.assertEqual(snap["remaining_usd"], "0.750000")
        self.assertEqual(snap["active_reservations"], 0)


if __name__ == "__main__":
    unittest.main()
