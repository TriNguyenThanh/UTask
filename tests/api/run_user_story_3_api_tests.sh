#!/usr/bin/env bash
# Chỉ chạy trên stack local/test; không dùng dữ liệu production.
set -euo pipefail
umask 077

API_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${API_DIR}/../.." && pwd)"
REPORT_DIR="${REPO_ROOT}/tests/reports/api"
COLLECTION_PATH="${API_DIR}/utask_user_story_3.postman_collection.json"
RENDERER_SCRIPT="${API_DIR}/render_api_report.py"
RUNTIME_ENV_PATH="${REPORT_DIR}/runtime-us3.postman_environment.json"
REPORT_JSON_PATH="${REPORT_DIR}/newman-us3-report.json"
JUNIT_XML_PATH="${REPORT_DIR}/newman-us3-junit.xml"
REPORT_HTML_PATH="${REPORT_DIR}/newman-us3-summary.html"
BASE_URL="${US3_BASE_URL:-http://localhost:8080}"
CORE_CONTAINER="${US3_CORE_CONTAINER:-utask-core-service-1}"
PYTHON_EXE="${US3_PYTHON:-python3}"
PROVIDER_ENV="${US3_PROVIDER_ENV:-}"
AI_CHAT_ENABLED="${US3_AI_CHAT:-false}"

for tool in docker newman curl "${PYTHON_EXE}"; do
  if ! command -v "${tool}" >/dev/null 2>&1; then
    echo "Thiếu lệnh ${tool}; xem tests/api/README.md." >&2
    exit 1
  fi
done
if ! docker info >/dev/null 2>&1; then
  echo "Chưa chạy API: Docker daemon không khả dụng. Khởi động Docker rồi chạy lại runner." >&2
  exit 1
fi

mkdir -p "${REPORT_DIR}"
SEED_OUTPUT_PATH="$(mktemp)"
cleanup() {
  # Không giữ mật khẩu hoặc JWT kể cả khi Newman/seed thất bại hay bị ngắt.
  rm -f "${SEED_OUTPUT_PATH}" "${RUNTIME_ENV_PATH}"
}
trap cleanup EXIT

echo "[1/4] Kiểm tra ba miền Core qua Gateway..."
for probe in "/api/auth/healthz" "/api/classroom/healthz" "/api/work/healthz"; do
  if ! curl -fsS --max-time 10 "${BASE_URL%/}${probe}" | "${PYTHON_EXE}" -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("status") == "ok" else 1)'; then
    echo "Dịch vụ ${probe} chưa sẵn sàng; không chạy Newman." >&2
    exit 1
  fi
done

echo "[2/4] Seed dữ liệu US3 riêng biệt bằng mô hình manage.py shell của US2..."
"${PYTHON_EXE}" - "${API_DIR}/seed_user_story_3_fixtures.py" <<'PY' | docker exec -i "${CORE_CONTAINER}" /app/.venv/bin/python manage.py shell > "${SEED_OUTPUT_PATH}"
import base64
import pathlib
import sys

payload = base64.b64encode(pathlib.Path(sys.argv[1]).read_bytes()).decode("ascii")
print(f"import base64; exec(base64.b64decode('{payload}').decode('utf-8'))")
PY

"${PYTHON_EXE}" - "${SEED_OUTPUT_PATH}" "${RUNTIME_ENV_PATH}" "${BASE_URL}" "${PROVIDER_ENV}" "${AI_CHAT_ENABLED}" <<'PY'
import json
import pathlib
import sys

raw = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
start = "__UTASK_US3_POSTMAN_ENV_START__"
end = "__UTASK_US3_POSTMAN_ENV_END__"
if start not in raw or end not in raw:
    raise SystemExit("Seed không tạo được Postman Environment; xem lỗi Core phía trên.")
environment = json.loads(raw.split(start, 1)[1].split(end, 1)[0].strip())
values = {entry["key"]: entry["value"] for entry in environment["values"]}
values["base_url"] = sys.argv[3].rstrip("/")
if sys.argv[4]:
    provider = json.loads(pathlib.Path(sys.argv[4]).read_text(encoding="utf-8"))
    required = {
        "provider_project_id", "provider_task_id", "provider_repo_id",
        "provider_leader_token", "provider_member_token", "provider_pr_ref",
        "provider_branch_ref", "provider_commit_ref",
    }
    if not isinstance(provider, dict) or set(provider) != required:
        raise SystemExit("US3_PROVIDER_ENV phải là JSON object đúng 8 khóa được liệt kê trong README.")
    if any(not isinstance(value, str) or not value.strip() for value in provider.values()):
        raise SystemExit("Mọi biến provider phải là chuỗi có giá trị; không chấp nhận dữ liệu trống.")
    if values["connection_enabled"] != "true":
        raise SystemExit("Nhóm provider yêu cầu WORK_GITHUB_CONNECTION_ENABLED=true trong Core đang chạy.")
    values.update(provider)
    values["provider_enabled"] = "true"
values["ai_chat_enabled"] = "true" if sys.argv[5] == "true" else "false"
environment["values"] = [
    {"key": key, "value": str(value), "type": "default", "enabled": True}
    for key, value in values.items()
]
pathlib.Path(sys.argv[2]).write_text(json.dumps(environment, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Nhóm quyền/xung đột kết nối: " + ("CHẠY" if values["connection_enabled"] == "true" else "BỎ QUA — cờ nhận lệnh tắt"))
print("Nhóm GitHub thật: " + ("CHẠY — dùng fixture được cung cấp" if values["provider_enabled"] == "true" else "BỎ QUA — chưa cấp US3_PROVIDER_ENV"))
print("Nhóm chat AI thật: " + ("CHẠY — gọi mô hình ngôn ngữ thật" if values["ai_chat_enabled"] == "true" else "BỎ QUA — đặt US3_AI_CHAT=true để bật"))
PY

echo "[3/4] Chạy Newman; dừng khi có assertion thất bại, không coi 503 là PASS..."
rm -f "${REPORT_JSON_PATH}" "${JUNIT_XML_PATH}" "${REPORT_HTML_PATH}"
set +e
newman run "${COLLECTION_PATH}" \
  -e "${RUNTIME_ENV_PATH}" \
  --bail failure \
  --timeout-request 80000 \
  -r "cli,json,junit" \
  --reporter-json-export "${REPORT_JSON_PATH}" \
  --reporter-junit-export "${JUNIT_XML_PATH}"
NEWMAN_EXIT=$?
set -e

echo "[4/4] Che thông tin xác thực và tổng kết phạm vi thực chạy..."
if [[ -f "${REPORT_JSON_PATH}" ]]; then
  "${PYTHON_EXE}" "${RENDERER_SCRIPT}" \
    --report "${REPORT_JSON_PATH}" \
    --html "${REPORT_HTML_PATH}" \
    --junit "${JUNIT_XML_PATH}" \
    --scrub-env "${RUNTIME_ENV_PATH}"
  "${PYTHON_EXE}" - "${REPORT_JSON_PATH}" <<'PY'
import json
import pathlib
import sys

report = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
def leaves(items):
    for item in items:
        if "request" in item:
            yield item
        yield from leaves(item.get("item", []))

planned = list(leaves(report["collection"]["item"]))
executions = report["run"].get("executions", [])
executed_ids = {entry["item"]["id"] for entry in executions}
not_executed = [item for item in planned if item["id"] not in executed_ids]
print(f"Request khai báo: {len(planned)}; request thực thi duy nhất: {len(executed_ids)}; lượt HTTP (gồm polling): {len(executions)}.")
print(f"Request không chạy (thiếu điều kiện hoặc dừng sớm): {len(not_executed)}; KHÔNG tính PASS.")
for item in not_executed:
    print("  CHƯA CHẠY: " + item["name"])
print(f"Số lỗi Newman ghi nhận: {len(report['run'].get('failures', []))}.")
PY
else
  echo "Không có báo cáo Newman; chưa có bằng chứng thực thi." >&2
fi

echo "Báo cáo (nếu đã tạo): ${REPORT_HTML_PATH}"
exit "${NEWMAN_EXIT}"
