"""JWT authentication. Every service carries this same module so that they all trust one shared secret."""

import os
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ALGORITHM = "HS256"

SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("The SECRET_KEY environment variable is required (see .env.example).")

bearer = HTTPBearer()


def create_token(subject: str, role: str, customer_id: int | None = None, expires_minutes: int = 30) -> str:
    claims = {
        "sub": subject,
        "role": role,
        "exp": datetime.now(UTC) + timedelta(minutes=expires_minutes),
    }
    if customer_id is not None:
        claims["cid"] = customer_id
    return jwt.encode(claims, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid token") from None
    if not payload.get("sub") or not payload.get("role"):
        raise HTTPException(status_code=401, detail="Invalid token")
    return {"email": payload["sub"], "role": payload["role"], "customer_id": payload.get("cid")}


def require_roles(*roles: str):
    """Dependency that only lets users with one of the given roles through."""

    def checker(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return current_user

    return checker
