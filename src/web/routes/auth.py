# -*- coding: utf-8 -*-
"""Portal Authentication & User Management API Routes (SQLite)."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from src.db.auth import SESSION_COOKIE_NAME, SESSION_TTL_SECONDS, auth_service
from src.web.deps import get_current_user, require_admin

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6)


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    password: str = Field(..., min_length=6, max_length=100)
    display_name: str = ""
    role: str = "USER"


@router.post("/login")
def login(req: LoginRequest, response: Response) -> Dict[str, Any]:
    res = auth_service.authenticate(req.username, req.password)
    if not res:
        raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu.")
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=res["token"],
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"ok": True, "user": res["user"], "token": res["token"]}


@router.post("/logout")
def logout(
    response: Response,
    vquant_session: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> Dict[str, Any]:
    auth_service.logout(vquant_session)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {"authenticated": True, "user": user}


@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        auth_service.change_password(user["id"], req.old_password, req.new_password)
        return {"ok": True, "message": "Đổi mật khẩu thành công."}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/users")
def list_users(_admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    return {"users": auth_service.list_users()}


@router.post("/users")
def create_user(
    req: CreateUserRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    try:
        created = auth_service.create_user(req.username, req.password, req.display_name, req.role)
        return {"ok": True, "user": created, "users": auth_service.list_users()}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/users/{user_id}")
def delete_user(
    user_id: str,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    try:
        deleted = auth_service.delete_user(user_id, actor_id=admin["id"])
        if not deleted:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
        return {"ok": True, "users": auth_service.list_users()}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
