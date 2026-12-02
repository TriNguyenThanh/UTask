$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PerfDir = $PSScriptRoot
$ReportDir = Join-Path $RepoRoot "tests\reports\performance"
$SeedScript = Join-Path $RepoRoot "tests\api\seed_api_fixtures.py"
$RendererScript = Join-Path $PerfDir "render_perf_report.py"
$LoadScript = Join-Path $PerfDir "load_test.js"
$SpikeScript = Join-Path $PerfDir "spike_test.js"
$BaseUrl = "http://localhost:8080"

$K6Exe = "C:\Program Files\k6\k6.exe"
if (-not (Test-Path $K6Exe)) {
    $cmd = Get-Command k6 -ErrorAction SilentlyContinue
    if (-not $cmd) {
        throw "Khong tim thay k6. Hay cai dat k6 truoc khi chay kiem thu hieu nang."
    }
    $K6Exe = $cmd.Source
}

$PythonExe = Join-Path $RepoRoot "apps\core-service\.venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null

Write-Host "[1/5] Kiem tra Gateway $BaseUrl..."
$health = Invoke-RestMethod -Uri "$BaseUrl/api/work/healthz" -TimeoutSec 10
if ($health.status -ne "ok") {
    throw "Work service khong o trang thai ok."
}

Write-Host "[2/5] Khoi tao du lieu do tai co lap & dang nhap lay JWT..."
$seedB64 = [Convert]::ToBase64String([System.IO.File]::ReadAllBytes($SeedScript))
$loaderPy = "import base64; exec(base64.b64decode('$seedB64').decode('utf-8'))"
$seedOutput = $loaderPy | docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell
if ($LASTEXITCODE -ne 0) {
    throw "Khoi tao fixture that bai."
}

$seedText = ($seedOutput -join "`n")
$startMarker = "__UTASK_POSTMAN_ENV_START__"
$endMarker = "__UTASK_POSTMAN_ENV_END__"
$startIdx = $seedText.IndexOf($startMarker)
$endIdx = $seedText.IndexOf($endMarker)
if ($startIdx -lt 0 -or $endIdx -le $startIdx) {
    throw "Khong doc duoc fixture JSON tu seed_api_fixtures.py."
}

$envObj = ($seedText.Substring($startIdx + $startMarker.Length, $endIdx - ($startIdx + $startMarker.Length)).Trim()) | ConvertFrom-Json
$vars = @{}
foreach ($entry in $envObj.values) {
    $vars[$entry.key] = $entry.value
}

$loginBody = @{ email = $vars["leader_email"]; password = $vars["password"] } | ConvertTo-Json
$loginResp = Invoke-RestMethod -Method Post -Uri "$BaseUrl/api/auth/login" -ContentType "application/json" -Body $loginBody
$token = $loginResp.data.access
if (-not $token) {
    throw "Khong lay duoc access token cho k6."
}

$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$os = Get-CimInstance Win32_OperatingSystem
$ramGb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
$k6Ver = (& $K6Exe version) -join " "
$machineInfo = @{
    cpu = $cpu.Name.Trim()
    cores = $cpu.NumberOfLogicalProcessors
    ram_gb = $ramGb
    os = "$($os.Caption) ($($os.OSArchitecture))"
    k6_version = $k6Ver.Trim()
} | ConvertTo-Json -Depth 3
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllText((Join-Path $ReportDir "machine-info.json"), $machineInfo, $utf8NoBom)

$env:BASE_URL = $BaseUrl
$env:AUTH_TOKEN = $token
$env:PROJECT_ID = $vars["project_id"]
$env:GITHUB_TASK_ID = $vars["github_task_id"]

$k6Exit = 0
try {
    Write-Host "[3/5] Chay Load Test (20 VU x 40s) 3 lan de lay trung binh p95..."
    foreach ($runIdx in @(1, 2, 3)) {
        Write-Host "--- Load Test Lan $runIdx/3 ---"
        $summaryPath = Join-Path $ReportDir "load-run-$runIdx.json"
        & $K6Exe run $LoadScript --summary-export $summaryPath
        if ($LASTEXITCODE -ne 0) {
            $k6Exit = $LASTEXITCODE
        }
        if ($runIdx -lt 3) {
            Start-Sleep -Seconds 3
        }
    }

    Start-Sleep -Seconds 3
    Write-Host "[4/5] Chay Spike Test (5 -> 60 -> 5 VU)..."
    $spikeSummaryPath = Join-Path $ReportDir "spike-run.json"
    & $K6Exe run $SpikeScript --summary-export $spikeSummaryPath
    if ($LASTEXITCODE -ne 0) {
        $k6Exit = $LASTEXITCODE
    }
}
finally {
    [Environment]::SetEnvironmentVariable("BASE_URL", $null, "Process")
    [Environment]::SetEnvironmentVariable("AUTH_TOKEN", $null, "Process")
    [Environment]::SetEnvironmentVariable("PROJECT_ID", $null, "Process")
    [Environment]::SetEnvironmentVariable("GITHUB_TASK_ID", $null, "Process")
}

Write-Host "[5/5] Xuat bao cao hieu nang HTML..."
& $PythonExe $RendererScript --report-dir $ReportDir

if ($k6Exit -ne 0) {
    Write-Warning "k6 co chi so vuot nguong threshold (exit code $k6Exit). Xem chi tiet trong $ReportDir\k6-summary.html."
    exit $k6Exit
}

Write-Host "Hoan tat kiem thu hieu nang! Bao cao: $(Join-Path $ReportDir 'k6-summary.html')"
