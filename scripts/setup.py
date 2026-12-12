from pathlib import Path
from secrets import token_hex

file = Path(".env.synthetic")
with file.open("x", encoding="ascii") as f:
    f.write(f"""APP_ENV=development
SECRET_KEY={token_hex(32)}
POSTGRES_PASSWORD={token_hex(24)}
REDIS_PASSWORD={token_hex(24)}
ALLOWED_ORIGINS=http://127.0.0.1:5050,http://localhost:5050
MARKET_DATA_MODE=synthetic
DEMO_MODE=true
""")
