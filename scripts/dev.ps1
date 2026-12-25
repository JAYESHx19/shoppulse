<#
.SYNOPSIS
    Windows PowerShell helper script for ShopPulse (alternative to Makefile when `make` is not installed).
.EXAMPLE
    .\scripts\dev.ps1 test
    .\scripts\dev.ps1 lint
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet("setup", "lint", "format", "test", "migrate", "seed", "run")]
    [string]$Task = "test"
)

$ErrorActionPreference = "Stop"

switch ($Task) {
    "setup" {
        python -m pip install -e ".[dev]"
        if (-not (Test-Path ".env")) {
            Copy-Item ".env.example" ".env"
            Write-Host "Created .env from .env.example"
        }
    }
    "lint" {
        python -m ruff check .
        python -m black --check .
    }
    "format" {
        python -m ruff check --fix .
        python -m black .
    }
    "test" {
        python -m pytest -v
    }
    "migrate" {
        python -m alembic upgrade head
    }
    "seed" {
        python -m app.seed
    }
    "run" {
        python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
    }
}
