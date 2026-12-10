#!/usr/bin/env bash
set -euo pipefail

QUICK=0
WITH_STRESS=0
for arg in "$@"; do
  case "$arg" in
    --quick)
      QUICK=1
      ;;
    --stress)
      WITH_STRESS=1
      ;;
    *)
      echo "Tham so khong hop le: $arg" >&2
      echo "Cach dung: bash tests/performance/user_story_2/run_user_story_2_performance_tests.sh [--quick] [--stress]" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PERF_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd -- "${PERF_DIR}/../.." && pwd)"
REPORT_DIR="${REPO_ROOT}/tests/reports/performance/user_story_2"
SEED_SCRIPT="${REPO_ROOT}/tests/api/seed_user_story_2_fixtures.py"
RENDER_SCRIPT="${PERF_DIR}/render_perf_report.py"
LOAD_SCRIPT="${SCRIPT_DIR}/load_test.js"
SPIKE_SCRIPT="${SCRIPT_DIR}/spike_test.js"
STRESS_SCRIPT="${SCRIPT_DIR}/stress_test.js"
BASE_URL="${BASE_URL:-http://localhost:8080}"

if ! command -v k6 >/dev/null 2>&1; then
  echo "Khong tim thay k6 trong PATH. Hay cai dat Grafana k6 truoc khi chay." >&2
  exit 1
fi

if [[ -n "${US2_PYTHON:-}" ]]; then
  PY_EXE="$US2_PYTHON"
elif [[ -x "${REPO_ROOT}/apps/core-service/.venv/bin/python" ]]; then
  PY_EXE="${REPO_ROOT}/apps/core-service/.venv/bin/python"
elif [[ -x "${REPO_ROOT}/apps/core-service/.venv/Scripts/python.exe" ]]; then
  PY_EXE="${REPO_ROOT}/apps/core-service/.venv/Scripts/python.exe"
elif command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1; then
  PY_EXE="$(command -v python3)"
else
  PY_EXE="$(command -v python)"
fi

cleanup() {
  unset TEACHER_TOKEN LEADER_TOKEN MEMBER_TOKEN JOINER_TOKEN \
    MEMBER_ID VALID_CLASS_CODE PROJECT_CREATE_ID PROJECT_WORKFLOW_ID WF_TASK_ID || true
}
trap cleanup EXIT

mkdir -p "$REPORT_DIR"
rm -f "${REPORT_DIR}/load-run-"*.json "${REPORT_DIR}/spike-run.json" "${REPORT_DIR}/stress-run.json"

echo "[1/5] Kiem tra Gateway ${BASE_URL}..."
for probe in "/api/auth/healthz" "/api/classroom/healthz" "/api/work/healthz"; do
  if ! curl -fsS "${BASE_URL}${probe}" | grep -q '"ok"'; then
    echo "Dich vu ${probe} khong o trang thai ok." >&2
    exit 1
  fi
done

echo "[2/5] Khoi tao du lieu co lap US2-01..US2-04 & US1-03, dang nhap lay JWT..."
SEED_OUTPUT="$(MSYS2_ARG_CONV_EXCL="/app" docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell < "$SEED_SCRIPT")"

VARS_JSON="$(
  SEED_OUTPUT="$SEED_OUTPUT" BASE_URL="$BASE_URL" "$PY_EXE" - <<'PYEOF'
import json, os, urllib.request

raw = os.environ["SEED_OUTPUT"]
start_marker = "__UTASK_US2_POSTMAN_ENV_START__"
end_marker = "__UTASK_US2_POSTMAN_ENV_END__"
start_idx = raw.index(start_marker) + len(start_marker)
end_idx = raw.index(end_marker)
env_obj = json.loads(raw[start_idx:end_idx].strip())
vals = {entry["key"]: entry["value"] for entry in env_obj.get("values", [])}

base = os.environ["BASE_URL"].rstrip("/")

def login(email: str, password: str) -> str:
    req = urllib.request.Request(
        f"{base}/api/auth/login",
        data=json.dumps({"email": email, "password": password}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))["data"]["access"]

pw = vals["password"]
out = {
    "TEACHER_TOKEN": login(vals["teacher1_email"], pw),
    "LEADER_TOKEN": login(vals["leader_email"], pw),
    "MEMBER_TOKEN": login(vals["member1_email"], pw),
    "JOINER_TOKEN": login(vals["joiner_email"], pw),
    "MEMBER_ID": vals["member1_id"],
    "VALID_CLASS_CODE": vals["valid_class_code"],
    "PROJECT_CREATE_ID": vals["project_create_id"],
    "PROJECT_WORKFLOW_ID": vals["project_workflow_id"],
    "WF_TASK_ID": vals["wf_task_assigned_id"],
}
print(json.dumps(out))
PYEOF
)"

export BASE_URL
for key in TEACHER_TOKEN LEADER_TOKEN MEMBER_TOKEN JOINER_TOKEN MEMBER_ID VALID_CLASS_CODE PROJECT_CREATE_ID PROJECT_WORKFLOW_ID WF_TASK_ID; do
  export "$key"="$("$PY_EXE" -c 'import json,sys; print(json.loads(sys.argv[1])[sys.argv[2]])' "$VARS_JSON" "$key")"
done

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

if hasattr(os, "sysconf"):
    mem_gb = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / (1024 ** 3), 1)
else:
    import ctypes

    class _MemStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    st = _MemStatus(dwLength=ctypes.sizeof(_MemStatus))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    mem_gb = round(st.ullTotalPhys / (1024 ** 3), 1)
info = {
    "cpu": cpu_model,
    "cores": os.cpu_count() or 1,
    "ram_gb": mem_gb,
    "os": platform.platform(),
    "k6_version": os.environ.get("K6_VERSION", "k6").strip(),
}
pathlib.Path(sys.argv[1]).write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
PYEOF

if [[ "$QUICK" -eq 1 ]]; then
  LOAD_RUNS=(1)
else
  LOAD_RUNS=(1 2 3)
fi

K6_EXIT=0
echo "[3/5] Chay Load Test User Story 2 (20 VU x 40s, ${#LOAD_RUNS[@]} lan)..."
for idx in "${LOAD_RUNS[@]}"; do
  echo "--- Load Test Lan ${idx}/${#LOAD_RUNS[@]} ---"
  set +e
  k6 run "$LOAD_SCRIPT" --summary-export "${REPORT_DIR}/load-run-${idx}.json"
  rc=$?
  set -e
  if [[ "$rc" -ne 0 ]]; then
    K6_EXIT=$rc
  fi
  if [[ "$idx" -lt "${#LOAD_RUNS[@]}" ]]; then
    sleep 3
  fi
done

sleep 3
echo "[4/5] Chay Spike Test User Story 2 (5 -> 60 -> 5 VU)..."
set +e
k6 run "$SPIKE_SCRIPT" --summary-export "${REPORT_DIR}/spike-run.json"
rc=$?
set -e
if [[ "$rc" -ne 0 ]]; then
  K6_EXIT=$rc
fi

if [[ "$WITH_STRESS" -eq 1 ]]; then
  sleep 3
  echo "[4b/5] Chay Stress Test User Story 2 (15 -> 35 -> 70 -> 0 VU)..."
  set +e
  k6 run "$STRESS_SCRIPT" --summary-export "${REPORT_DIR}/stress-run.json"
  rc=$?
  set -e
  if [[ "$rc" -ne 0 ]]; then
    K6_EXIT=$rc
  fi
fi

echo "[5/5] Xuat bao cao hieu nang HTML..."
"$PY_EXE" "$RENDER_SCRIPT" --report-dir "$REPORT_DIR"

if [[ "$K6_EXIT" -ne 0 ]]; then
  echo "CANH BAO: k6 co chi so vuot nguong threshold (exit code ${K6_EXIT}). Xem chi tiet trong ${REPORT_DIR}/k6-summary.html." >&2
  exit "$K6_EXIT"
fi

echo "Hoan tat kiem thu hieu nang User Story 2! Bao cao: ${REPORT_DIR}/k6-summary.html"
