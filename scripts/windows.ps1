$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
function Confirm-LocalStep {
    if ($LASTEXITCODE -ne 0) { throw "Local setup failed (exit $LASTEXITCODE)" }
}
if (-not (Test-Path .env.synthetic)) {
    python scripts/setup.py
    Confirm-LocalStep
}
uv sync --frozen --system-certs
Confirm-LocalStep
New-Item -ItemType Directory -Force .local | Out-Null
if (-not (Test-Path '.local/node_modules/@embedded-postgres/windows-x64/native/bin/postgres.exe')) {
    npm.cmd install --prefix .local @embedded-postgres/windows-x64@17.12.0-beta.19 --no-audit --no-fund
    Confirm-LocalStep
}
if (-not (Test-Path .local/redis/Redis-8.12.2-Windows-x64-msys2/redis-server.exe)) {
    curl.exe -fsSL https://github.com/redis-windows/redis-windows/releases/download/8.12.2/Redis-8.12.2-Windows-x64-msys2.zip -o .local/redis.zip
    Confirm-LocalStep
    if ((Get-FileHash .local/redis.zip).Hash -ne '885BBE7C561448D65B7330A74B173A215A9003EF6299EAF765D6E0F9F775C16A') { throw "Redis archive checksum mismatch" }
    Expand-Archive .local/redis.zip .local/redis
}
.venv/Scripts/python local.py start
Confirm-LocalStep
.venv/Scripts/python local.py flask --app app upgrade
Confirm-LocalStep
.venv/Scripts/python local.py flask --app app seed-demo
Confirm-LocalStep
npm.cmd --prefix frontend ci --no-audit --no-fund
Confirm-LocalStep
npm.cmd --prefix frontend run build
Confirm-LocalStep
.venv/Scripts/python -m ml.train --dataset synthetic --seed 42
Confirm-LocalStep
