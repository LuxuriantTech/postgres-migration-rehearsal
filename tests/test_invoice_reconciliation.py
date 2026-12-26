import pytest

from migration_rehearsal import reconciliation


@pytest.mark.parametrize(
    "after",
    [
        [(1, 200, "EUR"), (2, 100, "EUR")],
        [(1, 100, "EUR"), (3, 200, "EUR")],
        [(1, 100, "EUR"), (2, 200, "USD")],
        [(1, 100, "EUR"), (1, 100, "EUR"), (2, 200, "EUR")],
        [(1, 100, "EUR")],
    ],
)
def test_equal_totals_or_counts_are_not_reconciliation(after: list[tuple[int, int, str]]) -> None:
    with pytest.raises(RuntimeError, match="invoice"):
        reconciliation.verify_invoices([(1, 100), (2, 200)], after)


def test_reconciliation_uses_ids_instead_of_position() -> None:
    reconciliation.verify_invoices([(1, 100), (2, 0)], [(2, 0, "EUR"), (1, 100, "EUR")])
