from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from personal_finance.api.security import (
    CurrentUser, clear_session_cookie, session_token, set_session_cookie,
)
from personal_finance.auth.passwords import PasswordInvalid
from personal_finance.auth.repository import User
from personal_finance.books.editing import EditInvalid

login_router = APIRouter()  # the only API route open to anyone
router = APIRouter()


class LoginBody(BaseModel):
    username: str
    password: str


class PasswordBody(BaseModel):
    current_password: str
    new_password: str


class UserOut(BaseModel):
    username: str
    can_run_importers: bool


def _user_out(user: User) -> UserOut:
    return UserOut(username=user.username, can_run_importers=user.can_run_importers)


@login_router.post("/auth/login")
def login(request: Request, response: Response, body: LoginBody) -> UserOut:
    users, throttle = request.app.state.users, request.app.state.throttle
    if not users.any_users():
        raise HTTPException(
            409, "There are no accounts yet. Create yours with: uv run personal-finance users add <name>"
        )
    throttle.attempt(body.username)
    user = users.check_password(body.username, body.password)
    if user is None:
        raise HTTPException(401, "Wrong username or password.")
    throttle.succeeded(body.username)
    old = session_token(request)
    if old:
        users.end_session(old)
    set_session_cookie(request, response, users.start_session(user.id))
    return _user_out(user)


@router.get("/auth/me")
def me(user: CurrentUser) -> UserOut:
    return _user_out(user)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response) -> None:
    request.app.state.users.end_session(session_token(request))
    clear_session_cookie(request, response)


@router.post("/auth/logout-everywhere", status_code=204)
def logout_everywhere(request: Request, response: Response, user: CurrentUser) -> None:
    request.app.state.users.end_all_sessions(user.id)
    clear_session_cookie(request, response)


@router.post("/auth/password", status_code=204)
def change_password(request: Request, body: PasswordBody, user: CurrentUser) -> None:
    users, throttle = request.app.state.users, request.app.state.throttle
    throttle.attempt(user.username)
    if users.check_password(user.username, body.current_password) is None:
        raise EditInvalid([(("body", "current_password"), "That isn't your current password.")])
    throttle.succeeded(user.username)
    try:
        users.set_password(user.username, body.new_password, keep_token=session_token(request))
    except PasswordInvalid as error:
        raise EditInvalid([(("body", "new_password"), str(error))])
