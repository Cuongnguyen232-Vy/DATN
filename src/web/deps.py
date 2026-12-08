# -*- coding: utf-8 -*-
"""FastAPI authentication dependencies backed by SQLite sessions."""

from typing import Any, Dict, Optional

from fastapi import Cookie, Depends, Header, HTTPException, status

from src.db.auth import SESSION_COOKIE_NAME, auth_service


def _extract_token(
    vquant_session: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    authorization: Optional[str] = Header(default=None),
) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return vquant_session


def get_optional_user(token: Optional[str] = Depends(_extract_token)) -> Optional[Dict[str, Any]]:
    return auth_service.get_user_by_token(token)


def get_current_user(token: Optional[str] = Depends(_extract_token)) -> Dict[str, Any]:
    user = auth_service.get_user_by_token(token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập VQuant Portal.",
        )
    return user


def require_admin(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if str(user.get("role", "")).upper() != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ tài khoản ADMIN mới có quyền thực hiện thao tác này.",
        )
    return user
