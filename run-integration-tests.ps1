# run-integration-tests.ps1 : lance les tests fonctionnels + integration contre la stack
# Docker deja demarree (docker compose up -d), et sauvegarde le resultat dans docs\resultats\.
#
# Usage (depuis la racine du projet, venv active) :
#     .\run-integration-tests.ps1            # fonctionnels + integration
#     .\run-integration-tests.ps1 -Chaos     # + tests de panne (arretent des conteneurs)

param([switch]$Chaos)

$root = (Get-Location).Path
$enc = New-Object System.Text.UTF8Encoding($false)
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm"
$failed = 0

if (-not (Get-Command pytest -ErrorAction SilentlyContinue)) {
    Write-Host "pytest introuvable : active le venv (.venv\Scripts\Activate.ps1)" -ForegroundColor Red
    exit 2
}

function Run-Tests($title, $pytestArgs, $file) {
    Write-Host "=== $title ===" -ForegroundColor Cyan
    $out = & pytest @pytestArgs 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) { $script:failed++ }

    $summary = ($out -split "`n" | Where-Object { $_ -match " (passed|failed|error)" } | Select-Object -Last 1)
    Write-Host $summary

    $report = "$title - $stamp`r`n`r`n" + $out
    [System.IO.File]::WriteAllText((Join-Path $root $file), $report, $enc)
    Write-Host "Resultat sauvegarde : $file" -ForegroundColor Green
}

Run-Tests "Tests fonctionnels et integration (stack Docker)" @("-v") "docs\resultats\tests-fonctionnels-integration.txt"

if ($Chaos) {
    Run-Tests "Tests de panne (chaos)" @("-m", "chaos", "-v") "docs\resultats\tests-chaos.txt"
}

if ($failed -gt 0) { Write-Host "$failed serie(s) en echec" -ForegroundColor Red } else { Write-Host "Tous les tests passent." -ForegroundColor Green }