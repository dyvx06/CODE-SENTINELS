import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from .db import Login, SessionLocal, User

COOKIE = "codesentinel"
LIFETIME = timedelta(days=7)


def get_db():
    with SessionLocal() as db:
        yield db


Db = Annotated[Session, Depends(get_db)]


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = (bytes.fromhex(part) for part in stored.split(":"))
    return hmac.compare_digest(_scrypt(password, salt), digest)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def sign_in(db: Session, user: User, response: Response):
    token = secrets.token_urlsafe(32)
    db.add(Login(token_hash=_token_hash(token), user_id=user.id, expires_at=datetime.now(UTC) + LIFETIME))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=int(LIFETIME.total_seconds()), httponly=True, samesite="lax")


def sign_out(db: Session, token: str | None, response: Response):
    if token and (login := db.get(Login, _token_hash(token))):
        db.delete(login)
        db.commit()
    response.delete_cookie(COOKIE)


def current_user(db: Db, token: Annotated[str | None, Cookie(alias=COOKIE)] = None) -> User:
    login = db.get(Login, _token_hash(token)) if token else None
    if not login or login.expires_at < datetime.now(UTC):
        raise HTTPException(401, "Please sign in.")
    return db.get(User, login.user_id)


CurrentUser = Annotated[User, Depends(current_user)]
