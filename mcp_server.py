#!/usr/bin/env python3
"""Minimal zero-dependency stdio MCP server exposing BudgetGuard tools."""

from __future__ import annotations

import json
import os
import sys
from decimal import Decimal
from typing import Any, Dict

from budget_guard import BudgetError, BudgetGuard

SERVER_INFO = {"name": "budget-guard-mcp", "version": "0.1.0"}

TOOLS = [
    {
        "name": "budget_reserve",
        "description": "Reserve projected USD spend before calling an LLM provider. Fails closed if cap is unset/0 or exceeded.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "estimated_usd": {"type": "number", "minimum": 0},
                "provider": {"type": "string"},
            },
            "required": ["estimated_usd"],
        },
    },
    {
        "name": "budget_reconcile",
        "description": "Reconcile actual reported USD usage (including billed failures) and release the reservation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reservation_id": {"type": "string"},
                "actual_usd": {"type": "number", "minimum": 0},
            },
            "required": ["reservation_id", "actual_usd"],
        },
    },
    {
        "name": "budget_release",
        "description": "Release a reservation on an unbilled failure before failover.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reservation_id": {"type": "string"},
            },
            "required": ["reservation_id"],
        },
    },
    {
        "name": "budget_status",
        "description": "Return current cap, spent, reserved, and remaining USD balances.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _make_guard() -> BudgetGuard:
    raw = os.environ.get("BUDGET_CAP_USD", "0").strip()
    try:
        cap = Decimal(raw)
        if not cap.is_finite() or cap < 0:
            cap = Decimal("0")
    except Exception:
        cap = Decimal("0")
    return BudgetGuard(cap_usd=cap)


def handle_tool(guard: BudgetGuard, name: str, args: Dict[str, Any]) -> dict:
    if name == "budget_reserve":
        rid = guard.reserve(args["estimated_usd"], provider=str(args.get("provider", "unknown")))
        return {"reservation_id": rid, **guard.status()}
    if name == "budget_reconcile":
        return guard.reconcile(str(args["reservation_id"]), args["actual_usd"])
    if name == "budget_release":
        return guard.release(str(args["reservation_id"]))
    if name == "budget_status":
        return guard.status()
    raise ValueError(f"Unknown tool: {name}")


def _send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def main() -> int:
    guard = _make_guard()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}})
            continue
        if not isinstance(msg, dict):
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}})
            continue
        mid = msg.get("id")
        method = msg.get("method")

        if method == "initialize":
            _send({
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": SERVER_INFO,
                    "capabilities": {"tools": {}},
                },
            })
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            params = msg.get("params", {})
            tname = params.get("name", "")
            targs = params.get("arguments", {}) or {}
            try:
                payload = handle_tool(guard, tname, targs)
                _send({
                    "jsonrpc": "2.0",
                    "id": mid,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(payload)}],
                        "isError": False,
                    },
                })
            except (BudgetError, KeyError, ValueError) as exc:
                _send({
                    "jsonrpc": "2.0",
                    "id": mid,
                    "result": {
                        "content": [{"type": "text", "text": str(exc)}],
                        "isError": True,
                    },
                })
        elif mid is not None:
            _send({
                "jsonrpc": "2.0",
                "id": mid,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
