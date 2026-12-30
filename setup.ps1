# Creates the ottawa311 database and loads the city's files. Run it once.
# It asks for your PostgreSQL "postgres" password. psql reads it directly; this script never sees it.
param([int]$Port = 5433, [string]$Bin = "C:\Program Files\PostgreSQL\18\bin")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (Test-Path .env) { Write-Host "Already set up: .env exists. Nothing was changed."; exit 1 }

function New-RandomPassword {
    $bytes = New-Object byte[] 24
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    -join ($bytes | ForEach-Object { $_.ToString("x2") })
}

$env:PYTHONUTF8 = "1"
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    python -m venv .venv
    & $python -m pip install -q -r requirements.txt
    if ($LASTEXITCODE -ne 0) { Write-Host "Could not install the Python packages."; exit 1 }
}

$env:OTTAWA_OWNER_PW = New-RandomPassword
$env:OTTAWA_READER_PW = New-RandomPassword
try {
    Write-Host "Creating the database. Type your postgres password if asked."
    & "$Bin\psql.exe" -h localhost -p $Port -U postgres -d postgres -q -f sql\00_database.sql
    if ($LASTEXITCODE -ne 0) { Write-Host "The database was not created. See the message above."; exit 1 }

    $settings = "OTTAWA_HOST=localhost`nOTTAWA_PORT=$Port`nOTTAWA_DB=ottawa311`n" +
                "OTTAWA_OWNER_PW=$env:OTTAWA_OWNER_PW`nOTTAWA_READER_PW=$env:OTTAWA_READER_PW`n"
    [IO.File]::WriteAllText((Join-Path $PSScriptRoot ".env"), $settings)
} finally {
    Remove-Item Env:OTTAWA_OWNER_PW, Env:OTTAWA_READER_PW -ErrorAction SilentlyContinue
}

Write-Host "Loading 732,542 requests. This takes a minute or two."
& $python -m src.load data\requests_2025.csv data\requests_2026.csv
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host "Preparing the search. The first time, this downloads two language models (about 530 MB)."
& $python -m src.search --index
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host "Checking everything."
& $python -m pytest -q
exit $LASTEXITCODE
