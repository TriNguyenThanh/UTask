#!/usr/bin/env bash
set -euo pipefail

API_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${API_DIR}/../.." && pwd)"
REPORT_DIR="${REPO_ROOT}/tests/reports/api"
SEED_SCRIPT="${API_DIR}/seed_user_story_2_fixtures.py"
COLLECTION_PATH="${API_DIR}/utask_user_story_2.postman_collection.json"
RUNTIME_ENV_PATH="${REPORT_DIR}/runtime-us2.postman_environment.json"
REPORT_JSON_PATH="${REPORT_DIR}/newman-us2-report.json"
JUNIT_XML_PATH="${REPORT_DIR}/newman-us2-junit.xml"
REPORT_HTML_PATH="${REPORT_DIR}/newman-us2-summary.html"
RENDERER_SCRIPT="${API_DIR}/render_api_report.py"

mkdir -p "${REPORT_DIR}"

if ! command -v newman >/dev/null 2>&1; then
  echo "Khong tim thay lenh 'newman'. Hay cai dat Postman Newman (npm install -g newman) truoc khi chay." >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Khong tim thay lenh 'docker'." >&2
  exit 1
fi

PYTHON_EXE="${US2_PYTHON:-${REPO_ROOT}/apps/core-service/.venv/bin/python}"
if [[ ! -x "${PYTHON_EXE}" ]] && ! "${PYTHON_EXE}" -c "import sys" >/dev/null 2>&1; then
  if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" >/dev/null 2>&1; then
    PYTHON_EXE="python3"
  else
    PYTHON_EXE="python"
  fi
fi

echo "[1/4] Kiem tra Gateway http://localhost:8080..."
for probe in "/api/auth/healthz" "/api/classroom/healthz" "/api/work/healthz"; do
  if ! curl -fsS --max-time 10 "http://localhost:8080${probe}" | "${PYTHON_EXE}" -c 'import json, sys; data = json.load(sys.stdin); sys.exit(0 if data.get("status") == "ok" else 1)'; then
    echo "Dich vu ${probe} khong o trang thai ok." >&2
    exit 1
  fi
done

echo "[2/4] Khoi tao du lieu kiem thu co lap (US2-01..US2-04, US1-03)..."
SEED_OUTPUT_PATH="$(mktemp)"
cleanup_seed_tmp() {
  rm -f "${SEED_OUTPUT_PATH}"
}
trap cleanup_seed_tmp EXIT

"${PYTHON_EXE}" - "${SEED_SCRIPT}" <<'PY' | docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell > "${SEED_OUTPUT_PATH}"
import base64
import pathlib
import sys

payload = base64.b64encode(pathlib.Path(sys.argv[1]).read_bytes()).decode("ascii")
print(f"import base64; exec(base64.b64decode('{payload}').decode('utf-8'))")
PY

"${PYTHON_EXE}" - "${SEED_OUTPUT_PATH}" "${RUNTIME_ENV_PATH}" <<'PY'
import pathlib
import sys

raw = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
start_marker = "__UTASK_US2_POSTMAN_ENV_START__"
end_marker = "__UTASK_US2_POSTMAN_ENV_END__"
start_idx = raw.find(start_marker)
end_idx = raw.find(end_marker)
if start_idx < 0 or end_idx <= start_idx:
    raise SystemExit("Khong doc duoc payload Postman Environment tu output cua seed_user_story_2_fixtures.py.")

env_json = raw[start_idx + len(start_marker) : end_idx].strip() + "\n"
pathlib.Path(sys.argv[2]).write_text(env_json, encoding="utf-8")
PY

echo "[3/4] Chay Postman/Newman test suite (user_story_2) qua Nginx Gateway..."
rm -f "${REPORT_JSON_PATH}" "${JUNIT_XML_PATH}"
set +e
newman run "${COLLECTION_PATH}" \
  -e "${RUNTIME_ENV_PATH}" \
  -r "cli,json,junit" \
  --reporter-json-export "${REPORT_JSON_PATH}" \
  --reporter-junit-export "${JUNIT_XML_PATH}"
NEWMAN_EXIT=$?
set -e

echo "[4/4] Xoa token/mat khau tam trong report va tao file HTML tong hop..."
if [[ -f "${REPORT_JSON_PATH}" ]]; then
  "${PYTHON_EXE}" "${RENDERER_SCRIPT}" \
    --report "${REPORT_JSON_PATH}" \
    --html "${REPORT_HTML_PATH}" \
    --junit "${JUNIT_XML_PATH}" \
    --scrub-env "${RUNTIME_ENV_PATH}"
elif [[ -f "${RUNTIME_ENV_PATH}" ]]; then
  "${PYTHON_EXE}" - "${RUNTIME_ENV_PATH}" <<'PY'
import json
import pathlib
import sys

env_path = pathlib.Path(sys.argv[1])
data = json.loads(env_path.read_text(encoding="utf-8"))
for entry in data.get("values", []):
    key = str(entry.get("key", ""))
    if key == "password" or key.endswith("_token"):
        entry["value"] = ""
env_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY
fi

if [[ "${NEWMAN_EXIT}" -ne 0 ]]; then
  exit "${NEWMAN_EXIT}"
fi

echo "Hoan tat kiem thu API User Story 2! Bao cao HTML: ${REPORT_HTML_PATH}"
