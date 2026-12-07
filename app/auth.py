from __future__ import annotations

from fastapi import Request

from .errors import AuthenticationError, PermissionError
from .models import Session
from .store import Store


def session_from_request(request: Request, store: Store) -> Session:
    authorization = request.headers.get("Authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise AuthenticationError("No autorizado")

    session = store.get_session(token)
    if session is None:
        raise AuthenticationError("No autorizado")
    return session


def require_permission(session: Session, permission: str) -> None:
    if permission not in session.permissions:
        raise PermissionError("Permiso insuficiente")
