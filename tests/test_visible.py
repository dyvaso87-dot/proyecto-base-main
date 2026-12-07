from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.store import store

from .conftest import graphql


ACCOUNTS = """
query {
  accounts { id name }
}
"""

SERIES = """
query Series($accountId: ID!, $fromDate: Date!, $toDate: Date!) {
  accountFinancialSeries(
    accountId: $accountId
    fromDate: $fromDate
    toDate: $toDate
  ) {
    openingBalance
    closingBalance
    points {
      date
      totalIncome
      totalExpense
      net
      balance
    }
  }
}
"""

CREATE = """
mutation Create($input: CreateTransactionInput!) {
  createTransaction(input: $input) {
    id
    amount
    idempotencyKey
  }
}
"""


def transaction_input(
    *,
    key: str = "exam-key-001",
    amount: str = "25.00",
) -> dict:
    return {
        "accountId": "account-a-bank",
        "transactionDate": "2026-11-07",
        "transactionType": "INCOME",
        "amount": amount,
        "idempotencyKey": key,
    }


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_query_requires_a_valid_token(client: TestClient) -> None:
    response = client.post("/graphql", json={"query": ACCOUNTS})
    payload = response.json()
    assert payload["data"] is None
    assert payload["errors"][0]["message"] == "No autorizado"


def test_consulta_cannot_create_transactions(client: TestClient) -> None:
    payload = graphql(
        client,
        "consulta-empresa-a",
        CREATE,
        {"input": transaction_input()},
    )
    assert payload["data"] is None
    assert payload["errors"][0]["message"] == "Permiso insuficiente"


def assert_account_is_hidden(payload: dict, *secret_values: str) -> None:
    raw = json.dumps(payload, ensure_ascii=False)
    assert payload["data"] is None
    assert payload["errors"][0]["message"] == "Cuenta no disponible"
    for value in secret_values:
        assert value not in raw


def test_foreign_account_is_not_visible(client: TestClient) -> None:
    """TODO EXAMEN 1: inicialmente falla porque falta aislamiento por empresa."""
    payload = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        {
            "accountId": "account-b-private",
            "fromDate": "2026-11-01",
            "toDate": "2026-11-07",
        },
    )
    assert_account_is_hidden(payload, "Cuenta privada", "7500.00", "company-b")


def test_inactive_account_is_not_available(client: TestClient) -> None:
    """TODO EXAMEN 1: una cuenta inactiva tampoco debe revelar información."""
    payload = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        {
            "accountId": "account-a-closed",
            "fromDate": "2026-11-01",
            "toDate": "2026-11-07",
        },
    )
    assert_account_is_hidden(payload, "Cuenta cerrada", "300.00")


def test_company_owner_can_read_its_account(client: TestClient) -> None:
    payload = graphql(
        client,
        "admin-empresa-b",
        SERIES,
        {
            "accountId": "account-b-private",
            "fromDate": "2026-11-01",
            "toDate": "2026-11-07",
        },
    )
    assert "errors" not in payload
    series = payload["data"]["accountFinancialSeries"]
    assert series["openingBalance"] == "5000.00"
    assert series["closingBalance"] == "7500.00"


def test_series_preserves_financial_invariants(client: TestClient) -> None:
    """TODO EXAMEN 2: inicialmente falla por tres defectos en la serie."""
    payload = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        {
            "accountId": "account-a-bank",
            "fromDate": "2026-11-01",
            "toDate": "2026-11-07",
        },
    )
    assert "errors" not in payload
    series = payload["data"]["accountFinancialSeries"]

    assert series["openingBalance"] == "1200.00"
    assert series["closingBalance"] == "1450.00"
    assert len(series["points"]) == 7
    assert [point["date"] for point in series["points"]] == [
        "2026-11-01",
        "2026-11-02",
        "2026-11-03",
        "2026-11-04",
        "2026-11-05",
        "2026-11-06",
        "2026-11-07",
    ]
    assert series["points"] == [
        {"date": "2026-11-01", "totalIncome": "300.00", "totalExpense": "0.00", "net": "300.00", "balance": "1500.00"},
        {"date": "2026-11-02", "totalIncome": "0.00", "totalExpense": "100.00", "net": "-100.00", "balance": "1400.00"},
        {"date": "2026-11-03", "totalIncome": "0.00", "totalExpense": "0.00", "net": "0.00", "balance": "1400.00"},
        {"date": "2026-11-04", "totalIncome": "50.00", "totalExpense": "0.00", "net": "50.00", "balance": "1450.00"},
        {"date": "2026-11-05", "totalIncome": "0.00", "totalExpense": "0.00", "net": "0.00", "balance": "1450.00"},
        {"date": "2026-11-06", "totalIncome": "0.00", "totalExpense": "0.00", "net": "0.00", "balance": "1450.00"},
        {"date": "2026-11-07", "totalIncome": "0.00", "totalExpense": "0.00", "net": "0.00", "balance": "1450.00"},
    ]


def test_partial_period_uses_prior_active_transactions(client: TestClient) -> None:
    """TODO EXAMEN 2: el saldo inicial cambia cuando el período empieza después."""
    payload = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        {
            "accountId": "account-a-bank",
            "fromDate": "2026-11-04",
            "toDate": "2026-11-05",
        },
    )
    assert "errors" not in payload
    series = payload["data"]["accountFinancialSeries"]
    assert series["openingBalance"] == "1400.00"
    assert series["closingBalance"] == "1450.00"
    assert series["points"] == [
        {"date": "2026-11-04", "totalIncome": "50.00", "totalExpense": "0.00", "net": "50.00", "balance": "1450.00"},
        {"date": "2026-11-05", "totalIncome": "0.00", "totalExpense": "0.00", "net": "0.00", "balance": "1450.00"},
    ]


def test_cash_account_can_close_negative(client: TestClient) -> None:
    """TODO EXAMEN 2: Caja conserva sus días vacíos y su saldo negativo."""
    payload = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        {
            "accountId": "account-a-cash",
            "fromDate": "2026-11-01",
            "toDate": "2026-11-07",
        },
    )
    assert "errors" not in payload
    series = payload["data"]["accountFinancialSeries"]
    assert series["openingBalance"] == "100.00"
    assert series["closingBalance"] == "-50.00"
    assert len(series["points"]) == 7
    assert series["points"][0]["balance"] == "100.00"
    assert series["points"][1] == {
        "date": "2026-11-02",
        "totalIncome": "0.00",
        "totalExpense": "150.00",
        "net": "-150.00",
        "balance": "-50.00",
    }
    assert series["points"][-1]["balance"] == "-50.00"


def test_savings_account_returns_zero_days(client: TestClient) -> None:
    """TODO EXAMEN 2: una cuenta sin movimientos conserva todos los días."""
    payload = graphql(
        client,
        "admin-empresa-a",
        SERIES,
        {
            "accountId": "account-a-savings",
            "fromDate": "2026-11-01",
            "toDate": "2026-11-07",
        },
    )
    assert "errors" not in payload
    series = payload["data"]["accountFinancialSeries"]
    assert series["openingBalance"] == "0.00"
    assert series["closingBalance"] == "0.00"
    assert len(series["points"]) == 7
    assert all(point["net"] == "0.00" for point in series["points"])


def test_repeating_the_same_key_returns_the_same_transaction(
    client: TestClient,
) -> None:
    """TODO EXAMEN 3: inicialmente falla porque cada envío inserta otra fila."""
    variables = {"input": transaction_input()}
    first = graphql(client, "admin-empresa-a", CREATE, variables)
    second = graphql(client, "admin-empresa-a", CREATE, variables)

    assert "errors" not in first
    assert "errors" not in second
    assert (
        first["data"]["createTransaction"]["id"]
        == second["data"]["createTransaction"]["id"]
    )
    assert sum(item.idempotency_key == "exam-key-001" for item in store.transactions) == 1


def test_reusing_a_key_with_different_data_is_rejected(client: TestClient) -> None:
    """TODO EXAMEN 3: una llave no puede representar dos operaciones."""
    graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {"input": transaction_input(key="same-key", amount="25.00")},
    )
    second = graphql(
        client,
        "admin-empresa-a",
        CREATE,
        {"input": transaction_input(key="same-key", amount="26.00")},
    )

    assert second["data"] is None
    assert "otros datos" in second["errors"][0]["message"].lower()
    assert sum(item.idempotency_key == "same-key" for item in store.transactions) == 1
