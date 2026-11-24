# run-unit-tests.ps1 : lance les tests unitaires des 3 services dans Docker (Python 3.12,
# memes versions que la production) et sauvegarde le resultat dans docs\resultats\.
#
# Usage (depuis la racine du projet, Docker Desktop demarre) :
#     .\run-unit-tests.ps1

$root = (Get-Location).Path
$services = @("data-collection-service", "analysis-service", "alert-service")
$report = "Tests unitaires SmartAgri Monitor - " + (Get-Date -Format "yyyy-MM-dd HH:mm") + "`r`n"
$failed = 0

foreach ($s in $services) {
    Write-Host "=== $s ===" -ForegroundColor Cyan
    $cmd = "pip install -q --root-user-action=ignore --disable-pip-version-check -r requirements-dev.txt && pytest -v"
    $out = docker run --rm -v "${root}\${s}:/app" -w /app python:3.12-slim sh -c $cmd 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { $failed++ }

    $summary = ($out -split "`n" | Where-Object { $_ -match " (passed|failed|error)" } | Select-Object -Last 1)
    Write-Host $summary
    $report += "`r`n########## $s ##########`r`n" + $out
}

$enc = New-Object System.Text.UTF8Encoding($false)
$file = Join-Path $root "docs\resultats\tests-unitaires.txt"
[System.IO.File]::WriteAllText($file, $report, $enc)
Write-Host "Resultat sauvegarde : $file" -ForegroundColor Green

if ($failed -gt 0) { Write-Host "$failed service(s) en echec" -ForegroundColor Red } else { Write-Host "Tous les tests passent." -ForegroundColor Green }
