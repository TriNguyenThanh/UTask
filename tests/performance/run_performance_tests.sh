#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
REPORT_DIR="${REPO_ROOT}/tests/reports/performance"
SEED_SCRIPT="${REPO_ROOT}/tests/api/seed_api_fixtures.py"
RENDER_SCRIPT="${SCRIPT_DIR}/render_perf_report.py"
LOAD_SCRIPT="${SCRIPT_DIR}/load_test.js"
SPIKE_SCRIPT="${SCRIPT_DIR}/spike_test.js"
BASE_URL="${BASE_URL:-http://localhost:8080}"

if ! command -v k6 >/dev/null 2>&1; then
  echo "Khong tim thay k6 trong PATH. Hay cai dat Grafana k6 truoc khi chay." >&2
  exit 1
fi

if [[ -x "${REPO_ROOT}/apps/core-service/.venv/bin/python" ]]; then
  PY_EXE="${REPO_ROOT}/apps/core-service/.venv/bin/python"
else
  PY_EXE="$(command -v python3)"
fi

cleanup() {
  unset AUTH_TOKEN PROJECT_ID GITHUB_TASK_ID || true
}
trap cleanup EXIT

mkdir -p "$REPORT_DIR"

echo "[1/5] Kiem tra Gateway ${BASE_URL}..."
if ! curl -fsS "${BASE_URL}/api/work/healthz" | grep -q '"ok"'; then
  echo "Work service khong o trang thai ok." >&2
  exit 1
fi

echo "[2/5] Khoi tao du lieu do tai co lap & dang nhap lay JWT..."
SEED_OUTPUT="$(docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell < "$SEED_SCRIPT")"

VARS_JSON="$(
  SEED_OUTPUT="$SEED_OUTPUT" BASE_URL="$BASE_URL" "$PY_EXE" - <<'PYEOF'
import json, os, platform, urllib.request

raw = os.environ["SEED_OUTPUT"]
start_marker = "__UTASK_POSTMAN_ENV_START__"
end_marker = "__UTASK_POSTMAN_ENV_END__"
start_idx = raw.index(start_marker) + len(start_marker)
end_idx = raw.index(end_marker)
env_obj = json.loads(raw[start_idx:end_idx].strip())
vals = {entry["key"]: entry["value"] for entry in env_obj.get("values", [])}

req = urllib.request.Request(
    f"{os.environ['BASE_URL'].rstrip('/')}/api/auth/login",
    data=json.dumps({"email": vals["leader_email"], "password": vals["password"]}).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=15) as resp:
    token = json.loads(resp.read().decode("utf-8"))["data"]["access"]

print(json.dumps({
    "AUTH_TOKEN": token,
    "PROJECT_ID": vals["project_id"],
    "GITHUB_TASK_ID": vals["github_task_id"],
}))
PYEOF
)"

export BASE_URL
export AUTH_TOKEN="$("$PY_EXE" -c 'import json,sys; print(json.loads(sys.argv[1])["AUTH_TOKEN"])' "$VARS_JSON")"
export PROJECT_ID="$("$PY_EXE" -c 'import json,sys; print(json.loads(sys.argv[1])["PROJECT_ID"])' "$VARS_JSON")"
export GITHUB_TASK_ID="$("$PY_EXE" -c 'import json,sys; print(json.loads(sys.argv[1])["GITHUB_TASK_ID"])' "$VARS_JSON")"

K6_VERSION="$(k6 version 2>/dev/null | head -n 1 || echo "k6")"
K6_VERSION="$K6_VERSION" "$PY_EXE" - "${REPORT_DIR}/machine-info.json" <<'PYEOF'
import json, os, pathlib, platform, sys

cpu_model = platform.processor() or platform.machine()
cpuinfo = pathlib.Path("/proc/cpuinfo")
if cpuinfo.is_file():
    for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.lower().startswith("model name"):
            cpu_model = line.split(":", 1)[1].strip()
            break

mem_gb = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / (1024 ** 3), 1)
info = {
    "cpu": cpu_model,
    "cores": os.cpu_count() or 1,
    "ram_gb": mem_gb,
    "os": platform.platform(),
    "k6_version": os.environ.get("K6_VERSION", "k6").strip(),
}
pathlib.Path(sys.argv[1]).write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
PYEOF

K6_EXIT=0
echo "[3/5] Chay Load Test (20 VU x 40s) 3 lan de lay trung binh p95..."
for idx in 1 2 3; do
  echo "--- Load Test Lan ${idx}/3 ---"
  set +e
  k6 run "$LOAD_SCRIPT" --summary-export "${REPORT_DIR}/load-run-${idx}.json"
  rc=$?
  set -e
  if [[ "$rc" -ne 0 ]]; then
    K6_EXIT=$rc
  fi
  if [[ "$idx" -lt 3 ]]; then
    sleep 3
  fi
done

sleep 3
echo "[4/5] Chay Spike Test (5 -> 60 -> 5 VU)..."
set +e
k6 run "$SPIKE_SCRIPT" --summary-export "${REPORT_DIR}/spike-run.json"
rc=$?
set -e
if [[ "$rc" -ne 0 ]]; then
  K6_EXIT=$rc
fi

echo "[5/5] Xuat bao cao hieu nang HTML..."
"$PY_EXE" "$RENDER_SCRIPT" --report-dir "$REPORT_DIR"

if [[ "$K6_EXIT" -ne 0 ]]; then
  echo "CANH BAO: k6 co chi so vuot nguong threshold (exit code ${K6_EXIT}). Xem chi tiet trong ${REPORT_DIR}/k6-summary.html." >&2
  exit "$K6_EXIT"
fi

echo "Hoan tat kiem thu hieu nang! Bao cao: ${REPORT_DIR}/k6-summary.html"
