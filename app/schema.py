from __future__ import annotations

import asyncio
from datetime import date
from decimal import Decimal

import strawberry
from graphql import GraphQLError
from strawberry.types import Info

from .auth import session_from_request
from .errors import AuthenticationError, PermissionError, ValidationError
from .models import Account, FinancialPoint, FinancialSeries, Session, Transaction
from .services import build_financial_series, create_transaction


def money(value: Decimal) -> str:
    return f"{value:.2f}"


def context_values(info: Info) -> tuple[object, Session]:
    request = info.context["request"]
    store = info.context["store"]
    try:
        session = session_from_request(request, store)
    except AuthenticationError as error:
        raise GraphQLError(str(error)) from error
    return store, session


def graphql_error(error: Exception) -> GraphQLError:
    """Solo estos errores de dominio conservan su mensaje.

    ValidationError debe importarse desde app.errors. Un ValueError o
    Exception genérica se reemplaza por el mensaje de abajo y oculta la causa.
    """

    if isinstance(error, (AuthenticationError, PermissionError, ValidationError)):
        return GraphQLError(str(error))
    return GraphQLError("No fue posible completar la operación")


@strawberry.type
class ViewerType:
    name: str
    company_id: strawberry.ID
    permissions: list[str]

    @classmethod
    def from_model(cls, session: Session) -> "ViewerType":
        return cls(
            name=session.user_name,
            company_id=strawberry.ID(session.company_id),
            permissions=sorted(session.permissions),
        )


@strawberry.type
class AccountType:
    id: strawberry.ID
    name: str
    currency: str

    @classmethod
    def from_model(cls, account: Account) -> "AccountType":
        return cls(
            id=strawberry.ID(account.id),
            name=account.name,
            currency=account.currency,
        )


@strawberry.type
class FinancialPointType:
    date: date
    total_income: str
    total_expense: str
    net: str
    balance: str

    @classmethod
    def from_model(cls, point: FinancialPoint) -> "FinancialPointType":
        return cls(
            date=point.date,
            total_income=money(point.total_income),
            total_expense=money(point.total_expense),
            net=money(point.net),
            balance=money(point.balance),
        )


@strawberry.type
class FinancialSeriesType:
    account_id: strawberry.ID
    account_name: str
    currency: str
    from_date: date
    to_date: date
    opening_balance: str
    closing_balance: str
    points: list[FinancialPointType]

    @classmethod
    def from_model(cls, series: FinancialSeries) -> "FinancialSeriesType":
        return cls(
            account_id=strawberry.ID(series.account.id),
            account_name=series.account.name,
            currency=series.account.currency,
            from_date=series.from_date,
            to_date=series.to_date,
            opening_balance=money(series.opening_balance),
            closing_balance=money(series.closing_balance),
            points=[FinancialPointType.from_model(point) for point in series.points],
        )


@strawberry.type
class TransactionType:
    id: strawberry.ID
    account_id: strawberry.ID
    transaction_date: date
    transaction_type: str
    amount: str
    idempotency_key: str

    @classmethod
    def from_model(cls, transaction: Transaction) -> "TransactionType":
        return cls(
            id=strawberry.ID(transaction.id),
            account_id=strawberry.ID(transaction.account_id),
            transaction_date=transaction.transaction_date,
            transaction_type=transaction.transaction_type,
            amount=money(transaction.amount),
            idempotency_key=transaction.idempotency_key or "",
        )


@strawberry.input
class CreateTransactionInput:
    account_id: strawberry.ID
    transaction_date: date
    transaction_type: str
    amount: str
    idempotency_key: str


@strawberry.type
class Query:
    @strawberry.field
    def viewer(self, info: Info) -> ViewerType:
        _, session = context_values(info)
        return ViewerType.from_model(session)

    @strawberry.field
    def accounts(self, info: Info) -> list[AccountType]:
        store, session = context_values(info)
        if "accounts.read" not in session.permissions:
            raise GraphQLError("Permiso insuficiente")
        return [
            AccountType.from_model(account)
            for account in store.list_accounts(session.company_id)
        ]

    @strawberry.field
    async def account_financial_series(
        self,
        info: Info,
        account_id: strawberry.ID,
        from_date: date,
        to_date: date,
        delay_ms: int = 0,
    ) -> FinancialSeriesType:
        store, session = context_values(info)
        if delay_ms > 0:
            await asyncio.sleep(min(delay_ms, 2000) / 1000)
        try:
            series = build_financial_series(
                store,
                session,
                str(account_id),
                from_date,
                to_date,
            )
        except Exception as error:
            raise graphql_error(error) from error
        return FinancialSeriesType.from_model(series)


@strawberry.type
class Mutation:
    @strawberry.mutation
    def create_transaction(
        self,
        info: Info,
        input: CreateTransactionInput,
    ) -> TransactionType:
        store, session = context_values(info)
        try:
            transaction = create_transaction(
                store,
                session,
                account_id=str(input.account_id),
                transaction_date=input.transaction_date,
                transaction_type=input.transaction_type,
                amount_text=input.amount,
                idempotency_key=input.idempotency_key,
            )
        except Exception as error:
            raise graphql_error(error) from error
        return TransactionType.from_model(transaction)


schema = strawberry.Schema(query=Query, mutation=Mutation)
