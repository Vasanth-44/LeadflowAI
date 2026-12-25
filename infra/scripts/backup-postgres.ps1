param(
    [string]$DatabaseName = "leadflow",
    [string]$DbUser = "leadflow_admin",
    [string]$OutputDir = "infra/backups"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupFile = Join-Path $OutputDir "$DatabaseName-$timestamp.sql"

Write-Host "Creating PostgreSQL backup for '$DatabaseName' -> $backupFile"
docker compose exec -T postgres pg_dump -U $DbUser -d $DatabaseName --no-owner --no-acl | Set-Content -Path $backupFile -Encoding utf8
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed with exit code $LASTEXITCODE"
}

$sizeBytes = (Get-Item $backupFile).Length
if ($sizeBytes -le 0) {
    throw "Backup file is empty: $backupFile"
}
Write-Host "Backup completed cleanly ($sizeBytes bytes): $backupFile"
