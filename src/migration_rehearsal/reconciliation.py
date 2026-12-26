"""Per-invoice audit for the standalone synthetic PostgreSQL exercise."""

from __future__ import annotations

from typing import Any

import psycopg


def verify_invoices(before: list[tuple[int, int]], after: list[tuple[int, int, str]]) -> None:
    """Check all IDs, cents and currencies, independently of row order or totals."""
    expected = {key: (cents, "EUR") for key, cents in before}
    observed = {key: (minor, currency) for key, minor, currency in after}
    if len(expected) != len(before) or len(observed) != len(after) or expected != observed:
        raise RuntimeError("invoice reconciliation failed")


def verify_cutover(
    connection: psycopg.Connection[tuple[Any, ...]], before: list[tuple[int, int]]
) -> None:
    """Read at most one more row than expected, including on an empty source."""
    rows = connection.execute(
        "SELECT id, amount_minor, currency_code FROM invoices LIMIT %s", (len(before) + 1,)
    ).fetchall()
    verify_invoices(before, rows)
