"""Create local demo identities: a random signing secret and one random access code per account.

Writes .demo/secret and .demo/accounts.json (only keyed hashes of the codes), and prints the codes once.
The .demo/ folder is gitignored. Delete it and re-run to rotate every code.

Usage:  py scripts/make_demo_identities.py
"""
import json
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.identity import code_mac  # noqa: E402

DEMO = ROOT / ".demo"
ACCOUNTS = (
    [("CO-1", "COORDINATOR", "Coordinator", None)]
    + [(f"V{n}", "VOLUNTEER", f"Volunteer {n}", None) for n in (1, 2, 3)]
    + [(f"OP-{p}", "OPERATOR", f"Collection point {p}", f"CP-{p}") for p in "ABC"]
    + [(f"SH-{n}", "SHELTER", f"Shelter {n}", f"SH-{n}") for n in (1, 2, 3, 4)]
)


def main():
    if (DEMO / "accounts.json").exists():
        sys.exit(".demo/accounts.json already exists. Delete the .demo folder to rotate all codes.")
    DEMO.mkdir(exist_ok=True)
    secret = secrets.token_hex(32)
    (DEMO / "secret").write_text(secret, encoding="utf-8")
    rows, lines = [], []
    for account_id, role, name, scope in ACCOUNTS:
        code = "-".join(secrets.token_hex(2) for _ in range(4))
        rows.append({"id": account_id, "role": role, "name": name, "scope": scope,
                     "codeMac": code_mac(code, secret.encode())})
        lines.append(f"{account_id:<6} {role:<12} {code}")
    (DEMO / "accounts.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (DEMO / "codes.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Demo access codes (also saved to .demo/codes.txt, which is gitignored):\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
