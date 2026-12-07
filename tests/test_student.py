"""Pruebas propias del estudiante (TODO EXAMEN 5).

Cada prueba comprueba una condición que NO está en tests/test_visible.py.
"""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient

from app.store import store

from .conftest import graphql
from .test_visible import CREATE, SERIES, transaction_input


def test_student_financial_invariant(client: TestClient) -> None:
    """Un período de un solo día devuelve un único punto y el saldo cuadra."""
    payload = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        {
            "accountId": "account-a-bank",
            "fromDate": "2026-11-02",
            "toDate": "2026-11-02",
        },
    )
    assert "errors" not in payload
    series = payload["data"]["accountFinancialSeries"]

    # Saldo inicial: 1000 + 200 (31 oct) + 300 (1 nov) = 1500.
    assert series["openingBalance"] == "1500.00"
    assert len(series["points"]) == 1
    point = series["points"][0]
    assert point["date"] == "2026-11-02"
    assert Decimal(point["net"]) == Decimal(point["totalIncome"]) - Decimal(
        point["totalExpense"]
    )
    assert point["balance"] == series["closingBalance"] == "1400.00"


def test_student_security_case(client: TestClient) -> None:
    """Empresa B no puede crear movimientos en una cuenta de Empresa A."""
    before = len(store.transactions)
    payload = graphql(
        client,
        "admin-empresa-b",
        CREATE,
        {"input": transaction_input(key="intruso-001")},  # account-a-bank
    )

    assert payload["data"] is None
    assert payload["errors"][0]["message"] == "Cuenta no disponible"
    assert len(store.transactions) == before


def test_student_idempotency_case(client: TestClient) -> None:
    """Una llave distinta con datos idénticos crea otro movimiento legítimo,
    y un importe equivalente ('25.0' vs '25.00') cuenta como el mismo."""
    first = graphql(
        client, "admin-empresa-a", CREATE, {"input": transaction_input(key="k-1")}
    )
    other_key = graphql(
        client, "admin-empresa-a", CREATE, {"input": transaction_input(key="k-2")}
    )
    same_amount_other_format = graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {"input": transaction_input(key="k-1", amount="25.0")},
    )

    first_id = first["data"]["createTransaction"]["id"]
    assert other_key["data"]["createTransaction"]["id"] != first_id
    assert same_amount_other_format["data"]["createTransaction"]["id"] == first_id
    assert sum(t.idempotency_key in {"k-1", "k-2"} for t in store.transactions) == 2
