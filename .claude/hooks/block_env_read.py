"""
PreToolUse hook (Bash / PowerShell): block shell commands that touch backend/.env

backend/.env holds secrets (ENCRYPTION_KEY, HASH_PEPPER, ADMIN_TOKEN, SAFE_BROWSING_API_KEY).
The user asked that Claude never read it. The Read tool is blocked by a permission deny rule;
this hook covers shell commands such as `cat backend/.env` or `cd backend && type .env`.
To check whether a setting is on, use GET /api/v1/health instead of reading the file.

Exit code 2 = block the command and show stderr to Claude. backend/.env.example stays allowed.
"""
import json
import re
import sys

DIRECT = re.compile(r"backend[\\/]+\.env(?![\w.])", re.IGNORECASE)
BARE_ENV = re.compile(r"(?<![\w.])\.env(?![\w.])", re.IGNORECASE)


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    command = str((payload.get("tool_input") or {}).get("command", ""))
    hit = DIRECT.search(command) or ("backend" in command.lower() and BARE_ENV.search(command))
    if hit:
        print(
            "Blocked by project rule: backend/.env must not be read. "
            "Check settings through GET /api/v1/health instead.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
