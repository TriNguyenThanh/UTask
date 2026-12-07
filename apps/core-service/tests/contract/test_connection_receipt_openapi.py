"""OpenAPI hook compatibility for the internal GitHub connection receipt."""

from copy import deepcopy
from pathlib import Path

import pytest
import yaml
from drf_spectacular.generators import SchemaGenerator

from config.api_documentation import document_connection_receipt

pytestmark = pytest.mark.contract

RECEIPT_PATH = "/api/v1/internal/integration/projects/{project_id}/github/operations/{operation_id}"


@pytest.mark.parametrize(
    "schema",
    [
        {"paths": {}},
        {"paths": {RECEIPT_PATH: {}}, "components": {"schemas": {}}},
    ],
    ids=["without-receipt-path", "without-receipt-component"],
)
def test_receipt_hook_preserves_unrelated_or_incomplete_schema(schema):
    original = deepcopy(schema)

    result = document_connection_receipt(schema, generator=None, request=None, public=True)

    assert result is schema
    assert schema == original


def test_generated_receipt_documentation_matches_published_work_contract():
    schema = SchemaGenerator(urlconf="config.urls_domains.work").get_schema(public=True)
    contract_path = Path(__file__).resolve().parents[4] / "contracts/api/work-service.yaml"
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))

    for name in ("WorkGitHubOperationReceipt", "WorkGitHubOperationReceiptEnvelope"):
        assert schema["components"]["schemas"][name] == contract["components"]["schemas"][name]
    assert schema["paths"][RECEIPT_PATH] == contract["paths"][RECEIPT_PATH]
