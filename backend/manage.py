"""Admin CLI for API keys.

    python manage.py create-key <name> [--role admin|developer|viewer]
    python manage.py list-keys
    python manage.py revoke-key <name>
"""

import argparse
import asyncio

from sqlalchemy import select

from auth import ROLES, create_api_key
from database import async_session
from models import ApiKey


async def _run(args) -> None:
    async with async_session() as db:
        if args.command == "create-key":
            _, raw = await create_api_key(db, args.name, args.role)
            print(f"Created '{args.name}' ({args.role}). Save this key now; it is not shown again:\n{raw}")
        elif args.command == "list-keys":
            for k in (await db.execute(select(ApiKey).order_by(ApiKey.id))).scalars():
                state = "active" if k.is_active else "revoked"
                print(f"{k.name:<20} {k.role:<10} {k.key_prefix}...  {state}  last used: {k.last_used_at}")
        elif args.command == "revoke-key":
            row = (await db.execute(select(ApiKey).where(ApiKey.name == args.name))).scalar_one_or_none()
            if row is None:
                raise SystemExit(f"No key named '{args.name}'")
            row.is_active = False
            await db.commit()
            print(f"Revoked '{args.name}'")


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage AegisNet API keys")
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("create-key")
    c.add_argument("name")
    c.add_argument("--role", default="developer", choices=list(ROLES))
    sub.add_parser("list-keys")
    r = sub.add_parser("revoke-key")
    r.add_argument("name")
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()
