"""Request-scoped dependencies."""

from fastapi import Request

from app.db.repository import RcaStore


def get_store(request: Request) -> RcaStore:
    return request.app.state.store
