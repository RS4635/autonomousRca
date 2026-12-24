"""Role-based bearer authentication for application API routes."""

import hmac
from typing import Annotated, Callable

from fastapi import Header, HTTPException, Request, status


def require_api_role(role: str) -> Callable[..., str]:
    """Return a dependency that grants one API role using constant-time token checks."""
    if role not in {"read", "ingest", "operator"}:
        raise ValueError("unknown API role")

    def authorize(
        request: Request,
        authorization: Annotated[str | None, Header()] = None,
    ) -> str:
        settings = request.app.state.settings
        configured = {
            "read": settings.api_read_token,
            "ingest": settings.api_ingest_token,
            "operator": settings.api_operator_token,
        }
        scheme, separator, credential = authorization.partition(" ") if authorization else ("", "", "")
        provided = credential.strip() if separator and scheme.casefold() == "bearer" else ""
        candidates = []
        if role == "read":
            candidates.extend((configured["read"], configured["operator"]))
        elif role == "ingest":
            candidates.extend((configured["ingest"], configured["operator"]))
        else:
            candidates.append(configured["operator"])

        if not any(candidates):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="API role is not configured",
            )
        if not provided:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        for candidate in candidates:
            if candidate is not None and hmac.compare_digest(provided, candidate.get_secret_value()):
                request.state.api_role = role
                return role
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient API role",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return authorize
