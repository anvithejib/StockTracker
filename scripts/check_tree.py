"""Small offline regression scan. Only source assets and built JS, never dotenv files."""

import re
from pathlib import Path

patterns = [
    r"(?i)(?:postgres(?:ql)?|redis)://[^\s:/]+:[a-zA-Z0-9_-]{6,}@",
    r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----",
    r"(?i)(?:secret_key|api_key|access_token)\s*=\s*['\"][^'\"]{12,}['\"]",
    r"(?i)(?:ADMIN_USERS|ADMIN_CREDENTIALS)\s*=\s*\{",
]
paths = list(Path(".").glob("*.py"))
for name in [
    "backend",
    "frontend/src",
    "frontend/dist/assets",
    "static",
    "templates",
    "ml",
    "scripts",
]:
    paths += list(Path(name).rglob("*"))
issues = []
for path in paths:
    if path.suffix not in (".ts", ".tsx", ".js", ".py", ".sql", ".html", ".css"):
        continue
    source = path.read_text(encoding="utf8")
    if any(re.search(pattern, source) for pattern in patterns):
        issues.append(str(path))
if issues:
    raise SystemExit("Review potential credential material in " + ", ".join(issues))
print("No credential pattern matches in application, tests or built assets")
