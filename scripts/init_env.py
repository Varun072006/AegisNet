"""Create .env with fresh random secrets (never overwrites an existing .env).

    python scripts/init_env.py
"""

import secrets
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / ".env"
EXAMPLE = ENV.with_name(".env.example")


def main() -> int:
    if ENV.exists():
        print(f"{ENV} already exists; leaving it unchanged.")
        return 0
    text = EXAMPLE.read_text(encoding="utf-8")
    text = text.replace("POSTGRES_PASSWORD=", f"POSTGRES_PASSWORD={secrets.token_urlsafe(24)}", 1)
    ENV.write_text(text, encoding="utf-8")
    print(f"Created {ENV} with a random database password.")
    print("Add OPENAI_API_KEY / GEMINI_API_KEY there if you want cloud models.")
    print("The first admin API key is printed once in the backend logs on first start.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
