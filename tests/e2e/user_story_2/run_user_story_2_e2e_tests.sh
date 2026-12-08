#!/usr/bin/env bash
set -euo pipefail

HEADED=0
for arg in "$@"; do
  case "$arg" in
    --headed)
      HEADED=1
      ;;
    *)
      echo "Tham so khong hop le: $arg" >&2
      echo "Cach dung: bash tests/e2e/user_story_2/run_user_story_2_e2e_tests.sh [--headed]" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
E2E_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd -- "${E2E_DIR}/../.." && pwd)"

REPORT_DIR="${REPO_ROOT}/tests/reports/e2e/user_story_2"
SCREENSHOT_DIR="${REPORT_DIR}/screenshots"
FIXTURES_PATH="${REPORT_DIR}/us2-e2e-fixtures.json"
JUNIT_PATH="${REPORT_DIR}/us2-e2e-junit.xml"
HTML_PATH="${REPORT_DIR}/us2-e2e-summary.html"

SEED_SCRIPT="${SCRIPT_DIR}/seed_us2_e2e_fixtures.py"
PYTEST_INI="${SCRIPT_DIR}/pytest.ini"
RENDER_SCRIPT="${E2E_DIR}/render_e2e_report.py"
VENV_DIR="${E2E_DIR}/.venv"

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
    uv venv "$VENV_DIR" >&2
    uv pip install --python "${VENV_DIR}/bin/python" -r "${E2E_DIR}/requirements.txt" >&2
    echo "${VENV_DIR}/bin/python"
    return 0
  fi

  echo "Khong tim thay Python co san 'pytest' va 'playwright', va khong tim thay 'uv'." >&2
  echo "Hay cai dat: pip install -r tests/e2e/requirements.txt && python -m playwright install chromium" >&2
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

echo "[1/4] Kiem tra Docker Gateway http://localhost:8080..."
for probe in "/api/auth/healthz" "/api/classroom/healthz" "/api/work/healthz"; do
  if ! curl -fsS "http://localhost:8080${probe}" | grep -q '"ok"'; then
    echo "Dich vu ${probe} khong o trang thai ok." >&2
    exit 1
  fi
done

echo "[2/4] Khoi tao du lieu E2E co lap trong utask-core-service-1..."
LOCAL_TODAY="$(date +%Y-%m-%d)"
SEED_OUTPUT="$(
  docker exec -i -e "UTASK_E2E_LOCAL_DATE=${LOCAL_TODAY}" utask-core-service-1 \
    /app/.venv/bin/python manage.py shell < "$SEED_SCRIPT"
)"

SEED_OUTPUT="$SEED_OUTPUT" "$E2E_PY" - "$FIXTURES_PATH" <<'PYEOF'
import os, pathlib, sys
raw = os.environ["SEED_OUTPUT"]
start_marker = "__UTASK_US2_E2E_ENV_START__"
end_marker = "__UTASK_US2_E2E_ENV_END__"
start_idx = raw.find(start_marker)
end_idx = raw.find(end_marker)
if start_idx < 0 or end_idx <= start_idx:
    sys.stderr.write("Khong doc duoc payload JSON tu seed_us2_e2e_fixtures.py\n")
    sys.exit(1)
payload = raw[start_idx + len(start_marker) : end_idx].strip()
pathlib.Path(sys.argv[1]).write_text(payload + "\n", encoding="utf-8")
PYEOF

echo "[3/4] Chay Playwright E2E suite User Story 2 tren Chromium + Vite local..."
export E2E_FIXTURES_FILE="$FIXTURES_PATH"
export E2E_HEADED="$HEADED"

PYTEST_ARGS=(-m pytest "$SCRIPT_DIR" -c "$PYTEST_INI" "--junitxml=${JUNIT_PATH}")
if [[ "$HEADED" -eq 1 ]]; then
  PYTEST_ARGS+=(--headed)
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
  "$E2E_PY" -c "import json, pathlib; p = pathlib.Path('$FIXTURES_PATH'); d = json.loads(p.read_text(encoding='utf-8')); d['password'] = ''; p.write_text(json.dumps(d, indent=2) + '\n', encoding='utf-8')"
fi

echo "Bao cao HTML: $HTML_PATH"
echo "Anh chup man hinh: $SCREENSHOT_DIR"
exit "$PYTEST_EXIT"
