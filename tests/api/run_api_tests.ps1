$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ApiDir = $PSScriptRoot
$ReportDir = Join-Path $RepoRoot "tests\reports\api"
$SeedScript = Join-Path $ApiDir "seed_api_fixtures.py"
$CollectionPath = Join-Path $ApiDir "utask_btl.postman_collection.json"
$RuntimeEnvPath = Join-Path $ReportDir "runtime.postman_environment.json"
$ReportJsonPath = Join-Path $ReportDir "newman-report.json"
$JUnitXmlPath = Join-Path $ReportDir "newman-junit.xml"
$ReportHtmlPath = Join-Path $ReportDir "newman-summary.html"
$RendererScript = Join-Path $ApiDir "render_api_report.py"

New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null

if (-not (Get-Command newman -ErrorAction SilentlyContinue)) {
    throw "Khong tim thay lenh 'newman'. Hay cai dat Postman Newman (npm install -g newman) truoc khi chay."
}

$PythonExe = Join-Path $RepoRoot "apps\core-service\.venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

Write-Host "[1/4] Kiem tra Gateway http://localhost:8080..."
foreach ($probe in @("/api/auth/healthz", "/api/classroom/healthz", "/api/work/healthz")) {
    $resp = Invoke-RestMethod -Uri ("http://localhost:8080" + $probe) -TimeoutSec 10
    if ($resp.status -ne "ok") {
        throw "Dich vu $probe khong o trang thai ok."
    }
}

Write-Host "[2/4] Khoi tao du lieu kiem thu co lap trong Docker core-service..."
$seedB64 = [Convert]::ToBase64String([System.IO.File]::ReadAllBytes($SeedScript))
$loaderPy = "import base64; exec(base64.b64decode('$seedB64').decode('utf-8'))"
$seedOutput = $loaderPy | docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell
if ($LASTEXITCODE -ne 0) {
    throw "Lenh seed_api_fixtures.py that bai trong container utask-core-service-1."
}

$seedText = ($seedOutput -join "`n")
$startMarker = "__UTASK_POSTMAN_ENV_START__"
$endMarker = "__UTASK_POSTMAN_ENV_END__"
$startIdx = $seedText.IndexOf($startMarker)
$endIdx = $seedText.IndexOf($endMarker)
if ($startIdx -lt 0 -or $endIdx -le $startIdx) {
    throw "Khong doc duoc payload Postman Environment tu output cua seed_api_fixtures.py."
}

$envJson = $seedText.Substring($startIdx + $startMarker.Length, $endIdx - ($startIdx + $startMarker.Length)).Trim()
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllText($RuntimeEnvPath, $envJson, $utf8NoBom)

Write-Host "[3/4] Chay Postman/Newman test suite qua Nginx Gateway..."
$newmanExit = 0
try {
    & newman run $CollectionPath -e $RuntimeEnvPath -r "cli,json,junit" --reporter-json-export $ReportJsonPath --reporter-junit-export $JUnitXmlPath
    $newmanExit = $LASTEXITCODE
}
finally {
    Write-Host "[4/4] Xoa token/mat khau tam trong report va tao file HTML tong hop..."
    if (Test-Path $ReportJsonPath) {
        & $PythonExe $RendererScript --report $ReportJsonPath --html $ReportHtmlPath --junit $JUnitXmlPath --scrub-env $RuntimeEnvPath
    }
    elseif (Test-Path $RuntimeEnvPath) {
        & $PythonExe -c "import json, pathlib; p=pathlib.Path(r'$RuntimeEnvPath'); d=json.loads(p.read_text(encoding='utf-8')); [e.__setitem__('value','') for e in d.get('values',[]) if e.get('key')=='password' or str(e.get('key','')).endswith('_token')]; p.write_text(json.dumps(d, indent=2), encoding='utf-8')"
    }
}

if ($newmanExit -ne 0) {
    exit $newmanExit
}

Write-Host "Hoan tat kiem thu API! Bao cao HTML: $ReportHtmlPath"
