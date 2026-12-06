param(
    [switch]$Headed
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$E2eDir = $PSScriptRoot
$ReportDir = Join-Path $RepoRoot "tests\reports\e2e"
$SeedScript = Join-Path $E2eDir "seed_e2e_fixtures.py"
$FixturesPath = Join-Path $ReportDir "e2e-fixtures.json"
$JUnitPath = Join-Path $ReportDir "e2e-junit.xml"
$HtmlPath = Join-Path $ReportDir "e2e-summary.html"
$RendererScript = Join-Path $E2eDir "render_e2e_report.py"

function Resolve-E2ePython {
    $candidates = @(
        @{ Exe = "python"; Prefix = @() },
        @{ Exe = "py"; Prefix = @("-3.11") },
        @{ Exe = "py"; Prefix = @("-3") }
    )
    if ($env:E2E_PYTHON) {
        $candidates = @(@{ Exe = $env:E2E_PYTHON; Prefix = @() }) + $candidates
    }

    foreach ($cand in $candidates) {
        $exe = $cand.Exe
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) {
            continue
        }
        $probeArgs = @($cand.Prefix) + @("-c", "import pytest, playwright")
        & $exe @probeArgs 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            return $cand
        }
    }
    throw "Khong tim thay Python co san 'pytest' va 'playwright'. Hay cai dat: pip install -r tests/e2e/requirements.txt && python -m playwright install chromium (hoac dat bien E2E_PYTHON)."
}

$Py = Resolve-E2ePython

New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null

Write-Host "[1/4] Kiem tra Docker Gateway http://localhost:8080..."
foreach ($probe in @("/api/auth/healthz", "/api/classroom/healthz", "/api/work/healthz")) {
    $resp = Invoke-RestMethod -Uri ("http://localhost:8080" + $probe) -TimeoutSec 10
    if ($resp.status -ne "ok") {
        throw "Dich vu $probe khong o trang thai ok."
    }
}

Write-Host "[2/4] Khoi tao du lieu kiem thu E2E co lap trong Docker..."
$seedB64 = [Convert]::ToBase64String([System.IO.File]::ReadAllBytes($SeedScript))
$loaderPy = "import base64; exec(base64.b64decode('$seedB64').decode('utf-8'))"
$seedOutput = $loaderPy | docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell
if ($LASTEXITCODE -ne 0) {
    throw "Lenh seed_e2e_fixtures.py that bai trong utask-core-service-1."
}

$seedText = ($seedOutput -join "`n")
$startMarker = "__UTASK_E2E_ENV_START__"
$endMarker = "__UTASK_E2E_ENV_END__"
$startIdx = $seedText.IndexOf($startMarker)
$endIdx = $seedText.IndexOf($endMarker)
if ($startIdx -lt 0 -or $endIdx -le $startIdx) {
    throw "Khong doc duoc payload JSON tu seed_e2e_fixtures.py."
}

$fixtureJson = $seedText.Substring($startIdx + $startMarker.Length, $endIdx - ($startIdx + $startMarker.Length)).Trim()
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllText($FixturesPath, $fixtureJson, $utf8NoBom)

Write-Host "[3/4] Chay Playwright E2E suite tren Chromium + Vite local..."
Write-Host "[3/4] Chay bo Playwright E2E + Vite local..."
$env:E2E_FIXTURES_FILE = $FixturesPath
$env:E2E_HEADED = $(if ($Headed) { "1" } else { "0" })

$pytestArgs = @("-m", "pytest", $E2eDir, "-c", (Join-Path $E2eDir "pytest.ini"), "--junitxml=$JUnitPath")
if ($Headed) {
    $pytestArgs += "--headed"
}

$pytestExit = 0
try {
    $runPytestArgs = @($Py.Prefix) + $pytestArgs
    & $Py.Exe @runPytestArgs
    $pytestExit = $LASTEXITCODE
}
finally {
    Write-Host "[4/4] Xoa mat khau tam trong file fixture va xuat bao cao HTML..."
    [Environment]::SetEnvironmentVariable("E2E_FIXTURES_FILE", $null, "Process")
    [Environment]::SetEnvironmentVariable("E2E_HEADED", $null, "Process")
    if (Test-Path $JUnitPath) {
        $renderArgs = @($Py.Prefix) + @($RendererScript, "--junit", $JUnitPath, "--html", $HtmlPath, "--screenshots", (Join-Path $ReportDir "screenshots"), "--scrub-fixtures", $FixturesPath)
        & $Py.Exe @renderArgs
    }
    elseif (Test-Path $FixturesPath) {
        $scrubArgs = @($Py.Prefix) + @("-c", "import json, pathlib; p=pathlib.Path(r'$FixturesPath'); d=json.loads(p.read_text(encoding='utf-8')); d['password']=''; p.write_text(json.dumps(d, indent=2), encoding='utf-8')")
        & $Py.Exe @scrubArgs
    }
}

if ($pytestExit -ne 0) {
    exit $pytestExit
}

Write-Host "Hoan tat kiem thu E2E! Bao cao HTML: $HtmlPath"
