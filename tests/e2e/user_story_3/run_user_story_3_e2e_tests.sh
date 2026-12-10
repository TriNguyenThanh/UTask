#!/usr/bin/env bash
# E2E full-stack User Story 3 (Vite build + Nginx Gateway :8080 + Core/AI + Postgres 16 + Redis).
set -euo pipefail

HEADED=0
for arg in "$@"; do
  case "$arg" in
    --headed)
      HEADED=1
      ;;
    *)
      echo "Tham so khong hop le: $arg" >&2
      echo "Cach dung: bash tests/e2e/user_story_3/run_user_story_3_e2e_tests.sh [--headed]" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
E2E_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd -- "${E2E_DIR}/../.." && pwd)"

REPORT_DIR="${REPO_ROOT}/tests/reports/e2e/user_story_3"
SCREENSHOT_DIR="${REPORT_DIR}/screenshots"
FIXTURES_PATH="${REPORT_DIR}/us3-e2e-fixtures.json"
JUNIT_PATH="${REPORT_DIR}/us3-e2e-junit.xml"
HTML_PATH="${REPORT_DIR}/us3-e2e-summary.html"

CORE_SEED="${SCRIPT_DIR}/seed_us3_e2e_fixtures.py"
AI_SEED="${SCRIPT_DIR}/seed_us3_ai_plan.py"
PYTEST_INI="${SCRIPT_DIR}/pytest.ini"
RENDER_SCRIPT="${E2E_DIR}/render_e2e_report.py"
VENV_DIR="${E2E_DIR}/.venv"
GATEWAY_URL="${E2E_GATEWAY_URL:-http://localhost:8080}"

resolve_python() {
  if [[ -n "${E2E_PYTHON:-}" ]] && "$E2E_PYTHON" -c "import pytest, playwright" >/dev/null 2>&1; then
    echo "$E2E_PYTHON"
    return 0
  fi
  if [[ -x "${VENV_DIR}/bin/python" ]] && "${VENV_DIR}/bin/python" -c "import pytest, playwright" >/dev/null 2>&1; then
    echo "${VENV_DIR}/bin/python"
    return 0
  fi
  if command -v python3 >/dev/null 2>&1 && python3 -c "import pytest, playwright" >/dev/null 2>&1; then
    echo "python3"
    return 0
  fi
  if command -v uv >/dev/null 2>&1; then
    echo "[Setup] Tao virtualenv tai ${VENV_DIR} bang uv..." >&2
    uv venv --python python3 "$VENV_DIR" >&2
    uv pip install --python "${VENV_DIR}/bin/python" -r "${E2E_DIR}/requirements.txt" >&2
    echo "${VENV_DIR}/bin/python"
    return 0
  fi
  echo "Khong tim thay Python co 'pytest' va 'playwright', va khong tim thay 'uv'." >&2
  exit 1
}

ensure_chromium_installed() {
  local py_exe="$1"
  if ! "$py_exe" -c "import pathlib; from playwright.sync_api import sync_playwright; p = sync_playwright().start(); exe = pathlib.Path(p.chromium.executable_path); p.stop(); raise SystemExit(0 if exe.is_file() else 1)" >/dev/null 2>&1; then
    echo "[Setup] Dang cai dat Chromium cho Playwright..." >&2
    "$py_exe" -m playwright install chromium >&2
  fi
}

E2E_PY="$(resolve_python)"
ensure_chromium_installed "$E2E_PY"
mkdir -p "$REPORT_DIR" "$SCREENSHOT_DIR"

echo "[1/4] Kiem tra Docker Gateway (${GATEWAY_URL}) va container ai-service..."
for probe in "/api/auth/healthz" "/api/classroom/healthz" "/api/work/healthz"; do
  if ! curl -fsS --max-time 10 "${GATEWAY_URL%/}${probe}" | "$E2E_PY" -c 'import json, sys; sys.exit(0 if json.load(sys.stdin).get("status") == "ok" else 1)'; then
    echo "Dich vu ${probe} chua san sang." >&2
    exit 1
  fi
done
if ! docker exec utask-ai-service-1 /app/.venv/bin/python -c "import sys; sys.exit(0)" >/dev/null 2>&1; then
  echo "Container utask-ai-service-1 chua san sang (can profile ai-service)." >&2
  exit 1
fi

echo "[2/4] Seed du lieu Core DB + Redis + ai_chat_plan cho US3..."
CORE_SEED_OUT="$(
  "$E2E_PY" - "$CORE_SEED" <<'PYEOF' | docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell
import base64, pathlib, sys
payload = base64.b64encode(pathlib.Path(sys.argv[1]).read_bytes()).decode("ascii")
print(f"import base64; exec(base64.b64decode('{payload}').decode('utf-8'))")
PYEOF
)"

CORE_SEED_OUT="$CORE_SEED_OUT" "$E2E_PY" - "$FIXTURES_PATH" <<'PYEOF'
import json, os, pathlib, sys
raw = os.environ["CORE_SEED_OUT"]
s, e = "__UTASK_US3_E2E_ENV_START__", "__UTASK_US3_E2E_ENV_END__"
if s not in raw or e not in raw:
    sys.stderr.write("Khong doc duoc payload JSON tu seed_us3_e2e_fixtures.py\n")
    sys.exit(1)
data = json.loads(raw.split(s, 1)[1].split(e, 1)[0].strip())
pathlib.Path(sys.argv[1]).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PYEOF

mapfile -t AI_META < <("$E2E_PY" - "$FIXTURES_PATH" <<'PYEOF' | tr -d '\r'
import json, pathlib, sys
d = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
print(d["project_id"])
print(d["leader_id"])
print(d["todo_state_id"])
print(d["ai_title"])
print(d["ai_preview_title"])
PYEOF
)

AI_SEED_OUT="$(
  docker exec -i \
    -e "US3_PROJECT_ID=${AI_META[0]}" \
    -e "US3_OWNER_ID=${AI_META[1]}" \
    -e "US3_TODO_STATE_ID=${AI_META[2]}" \
    -e "US3_AI_TITLE=${AI_META[3]}" \
    -e "US3_AI_PREVIEW_TITLE=${AI_META[4]}" \
    utask-ai-service-1 /app/.venv/bin/python - < "$AI_SEED"
)"

AI_SEED_OUT="$AI_SEED_OUT" "$E2E_PY" - "$FIXTURES_PATH" <<'PYEOF'
import json, os, pathlib, sys
raw = os.environ["AI_SEED_OUT"]
s, e = "__UTASK_US3_AI_PLAN_START__", "__UTASK_US3_AI_PLAN_END__"
if s not in raw or e not in raw:
    sys.stderr.write("Khong doc duoc payload JSON tu seed_us3_ai_plan.py\n")
    sys.exit(1)
ai_plans = json.loads(raw.split(s, 1)[1].split(e, 1)[0].strip())
p = pathlib.Path(sys.argv[1])
data = json.loads(p.read_text(encoding="utf-8"))
data["ai_plans"] = ai_plans
p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PYEOF

echo "[3/4] Chay Playwright E2E full-stack User Story 3 (Vite 5176 -> Gateway 8080)..."
export E2E_FIXTURES_FILE="$FIXTURES_PATH"
export E2E_HEADED="$HEADED"

PYTEST_ARGS=(-m pytest "$SCRIPT_DIR" -c "$PYTEST_INI" "--junitxml=${JUNIT_PATH}")
if [[ "$HEADED" -eq 1 ]]; then
  PYTEST_ARGS+=(--us3-headed)
fi

set +e
"$E2E_PY" "${PYTEST_ARGS[@]}"
PYTEST_EXIT=$?
set -e

echo "[4/4] Xoa mat khau tam trong file fixture va xuat bao cao HTML..."
unset E2E_FIXTURES_FILE E2E_HEADED
if [[ -f "$JUNIT_PATH" ]]; then
  "$E2E_PY" "$RENDER_SCRIPT" \
    --junit "$JUNIT_PATH" \
    --html "$HTML_PATH" \
    --screenshots "$SCREENSHOT_DIR" \
    --scrub-fixtures "$FIXTURES_PATH"
elif [[ -f "$FIXTURES_PATH" ]]; then
  "$E2E_PY" - "$FIXTURES_PATH" <<'PYEOF'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
d = json.loads(p.read_text(encoding="utf-8"))
if isinstance(d, dict) and "password" in d:
    d["password"] = ""
p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PYEOF
fi

echo "Bao cao HTML: $HTML_PATH"
echo "Anh chup man hinh: $SCREENSHOT_DIR"
exit "$PYTEST_EXIT"
