# Preflight for the stage demo. Run from the repo root:
#   powershell -ExecutionPolicy Bypass -File scripts/preflight.ps1
# Prints a one-screen OK/FAIL table. Never prints secret values.

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root
$script:rows = @()
function Add-Row($name, $ok, $detail) {
    $script:rows += [pscustomobject]@{ Check = $name; Status = $(if ($ok) { "OK" } else { "FAIL" }); Detail = $detail }
}

# 1. python
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
    $ver = (& python --version 2>&1 | Out-String).Trim()
    Add-Row "python" ($ver -match "Python 3\.1[1-9]") $ver
} else { Add-Row "python" $false "python not on PATH" }

# 2. .env keys (names only)
if (Test-Path ".env") {
    $names = Get-Content ".env" | Where-Object { $_ -match "^\s*[A-Za-z_][A-Za-z0-9_]*\s*=" -and $_ -notmatch "^\s*#" } |
        ForEach-Object { ($_ -split "=", 2)[0].Trim() }
    $hasGemini = ($names | Where-Object { $_ -match "GEMINI|GOOGLE_API" }).Count -gt 0
    Add-Row ".env keys" $hasGemini ("present: " + ($names -join ", "))
} else { Add-Row ".env keys" $false ".env missing (copy .env.example)" }

# 3. pytest
$pt = & python -m pytest -q 2>&1 | Out-String
$ptOk = ($LASTEXITCODE -eq 0) -or ($LASTEXITCODE -eq 5)
$summary = ($pt -split "`n" | Where-Object { $_ -match "passed|failed|error|skipped|no tests" } | Select-Object -Last 1)
if (-not $summary) { $summary = "exit $LASTEXITCODE" }
Add-Row "pytest" $ptOk $summary.Trim()

# 4. streamlit importable
& python -c "import streamlit" 2>$null
Add-Row "streamlit import" ($LASTEXITCODE -eq 0) $(if ($LASTEXITCODE -eq 0) { (& python -c "import streamlit;print(streamlit.__version__)" 2>&1 | Out-String).Trim() } else { "pip install -r requirements.txt" })

# 5. customer_agent importable
& python -c "import customer_agent" 2>$null
Add-Row "customer_agent import" ($LASTEXITCODE -eq 0) $(if ($LASTEXITCODE -eq 0) { "ok" } else { "customer_agent.py missing or broken" })

# 6. demo JSON parses
& python -c "import json,glob;[json.load(open(f,encoding='utf-8')) for f in glob.glob('demo/**/*.json',recursive=True)]" 2>$null
Add-Row "demo JSON" ($LASTEXITCODE -eq 0) "demo/menu.json + conversations"

# 7. webhook health (optional)
try {
    $resp = Invoke-WebRequest -Uri "http://localhost:8000/health" -UseBasicParsing -TimeoutSec 2
    Add-Row "webhook /health" ($resp.StatusCode -eq 200) ("HTTP " + $resp.StatusCode)
} catch {
    Add-Row "webhook /health" $true "not running (optional until T2)"
}

Write-Host ""
Write-Host "=== Dukaan Team preflight ===" -ForegroundColor Cyan
$rows | Format-Table -AutoSize | Out-String | Write-Host
$fails = @($rows | Where-Object { $_.Status -eq "FAIL" }).Count
if ($fails -gt 0) { Write-Host "$fails check(s) FAILED" -ForegroundColor Red; exit 1 }
Write-Host "ALL OK" -ForegroundColor Green
exit 0
