#!/usr/bin/env bash
# UI automation User Story 3; chỉ chạy trên môi trường local/test.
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
JUNIT_PATH="${REPORT_DIR}/us3-e2e-junit.xml"
HTML_PATH="${REPORT_DIR}/us3-e2e-summary.html"

PYTEST_INI="${SCRIPT_DIR}/pytest.ini"
RENDER_SCRIPT="${E2E_DIR}/render_e2e_report.py"
VENV_DIR="${SCRIPT_DIR}/.venv"

resolve_python() {
  if [[ -n "${E2E_PYTHON:-}" ]] && "$E2E_PYTHON" -c "import pytest, playwright" >/dev/null 2>&1; then
    echo "$E2E_PYTHON"
    return 0
  fi
  if [[ -x "${VENV_DIR}/bin/python" ]] && "${VENV_DIR}/bin/python" -c "import pytest, playwright" >/dev/null 2>&1; then
    echo "${VENV_DIR}/bin/python"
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

echo "[1/2] Chay Playwright UI automation User Story 3 tren Chromium + Vite local..."
PYTEST_ARGS=(-m pytest "$SCRIPT_DIR" -c "$PYTEST_INI" "--junitxml=${JUNIT_PATH}")
if [[ "$HEADED" -eq 1 ]]; then
  PYTEST_ARGS+=(--us3-headed)
fi

set +e
"$E2E_PY" "${PYTEST_ARGS[@]}"
PYTEST_EXIT=$?
set -e

echo "[2/2] Xuat bao cao HTML..."
if [[ -f "$JUNIT_PATH" ]]; then
  "$E2E_PY" "$RENDER_SCRIPT" \
    --junit "$JUNIT_PATH" \
    --html "$HTML_PATH" \
    --screenshots "$SCREENSHOT_DIR"
fi

echo "Bao cao HTML: $HTML_PATH"
exit "$PYTEST_EXIT"
