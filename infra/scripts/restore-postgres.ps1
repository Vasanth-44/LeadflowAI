param(
    [Parameter(Mandatory = $true)][string]$BackupFile,
    [Parameter(Mandatory = $true)][string]$TargetDatabase,
    [string]$DbUser = "leadflow_admin"
)

$ErrorActionPreference = "Stop"
if ($TargetDatabase -eq "leadflow") {
    throw "Safety guard: never overwrite live 'leadflow' directly without creating a scratch target or confirming downtime."
}
if (-not (Test-Path $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}

Write-Host "Recreating isolated target database '$TargetDatabase'..."
docker compose exec -T postgres psql -U $DbUser -d postgres -c "DROP DATABASE IF EXISTS `"$TargetDatabase`";"
docker compose exec -T postgres psql -U $DbUser -d postgres -c "CREATE DATABASE `"$TargetDatabase`";"

Write-Host "Restoring '$BackupFile' into '$TargetDatabase'..."
Get-Content -Raw -Path $BackupFile | docker compose exec -T postgres psql -U $DbUser -d $TargetDatabase | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Restore failed with exit code $LASTEXITCODE"
}

Write-Host "Verifying restored lead count..."
docker compose exec -T postgres psql -U $DbUser -d $TargetDatabase -c "SELECT count(*) AS restored_leads FROM leads;"
