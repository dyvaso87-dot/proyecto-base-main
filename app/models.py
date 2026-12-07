from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal


TransactionType = Literal["INCOME", "EXPENSE"]


@dataclass(frozen=True)
class Session:
    token: str
    user_name: str
    company_id: str
    permissions: frozenset[str]


@dataclass(frozen=True)
class Account:
    id: str
    company_id: str
    name: str
    opening_balance: Decimal
    currency: str = "MXN"
    is_active: bool = True


@dataclass(frozen=True)
class Transaction:
    id: str
    account_id: str
    transaction_date: date
    transaction_type: TransactionType
    amount: Decimal
    is_active: bool = True
    idempotency_key: str | None = None


@dataclass(frozen=True)
class FinancialPoint:
    date: date
    total_income: Decimal
    total_expense: Decimal
    net: Decimal
    balance: Decimal


@dataclass(frozen=True)
class FinancialSeries:
    account: Account
    from_date: date
    to_date: date
    opening_balance: Decimal
    closing_balance: Decimal
    points: tuple[FinancialPoint, ...]
