"""API-key authentication and role-based permissions.

Keys are stored hashed (SHA-256) in the `api_keys` table. Each key has a unique
name (its identity in logs and rate limits) and a role.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import ApiKey

security = HTTPBearer(auto_error=False)

# Role definitions and permissions
ROLES = {
    "admin": ["manage_models", "view_analytics", "view_logs", "chat"],
    "developer": ["view_analytics", "chat"],
    "viewer": ["view_analytics"],
}

KEY_PREFIX = "ag-"


@dataclass
class AuthContext:
    key_id: int
    name: str
    role: str


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


async def create_api_key(
    db: AsyncSession, name: str, role: str = "developer", raw_key: Optional[str] = None
) -> Tuple[ApiKey, str]:
    """Create and store a key. Returns (row, raw_key); the raw key is never stored."""
    if role not in ROLES:
        raise ValueError(f"Unknown role '{role}'. Choose from: {', '.join(ROLES)}")
    raw_key = raw_key or generate_key()
    row = ApiKey(name=name, key_hash=hash_key(raw_key), key_prefix=raw_key[:8], role=role)
    db.add(row)
    await db.commit()
    return row, raw_key


async def bootstrap_admin_key(db: AsyncSession, preset_key: Optional[str]) -> Optional[str]:
    """On first start (no keys at all), create an admin key. Returns the raw key if one was
    generated (so it can be shown once), or None if keys already existed / a preset was used."""
    existing = (await db.execute(select(ApiKey.id).limit(1))).first()
    if existing:
        return None
    _, raw = await create_api_key(db, name="admin", role="admin", raw_key=preset_key)
    return None if preset_key else raw


async def verify_api_key(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    """Validate the bearer token and return the caller's identity."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API Key",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or not credentials.credentials:
        raise unauthorized

    result = await db.execute(
        select(ApiKey).where(ApiKey.key_hash == hash_key(credentials.credentials))
    )
    row = result.scalar_one_or_none()
    if row is None or not row.is_active:
        raise unauthorized

    row.last_used_at = datetime.now(timezone.utc)
    await db.commit()
    return AuthContext(key_id=row.id, name=row.name, role=row.role)


def require_permission(permission: str):
    """Dependency factory: the caller's role must grant `permission`."""

    async def checker(ctx: AuthContext = Depends(verify_api_key)) -> AuthContext:
        if permission not in ROLES.get(ctx.role, []):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation not permitted for role: {ctx.role}",
            )
        return ctx

    return checker


def effective_user_id(ctx: AuthContext, requested: Optional[str]) -> str:
    """Identity recorded in logs and rate limits: always anchored to the API key, so a
    caller cannot impersonate another key or dodge rate limits by changing `user_id`."""
    if requested and requested != "anonymous":
        return f"{ctx.name}:{requested}"[:255]
    return ctx.name
