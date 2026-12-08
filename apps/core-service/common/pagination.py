"""Page-based and signed-cursor pagination helpers shared across Core Service."""

from django.core import signing
from django.db.models import Q
from django.utils.dateparse import parse_datetime
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from common.errors import CoreAPIError
from common.serialization import payload_hash


class StandardPagePagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "limit"
    max_page_size = 100

    def get_paginated_response_schema(self, schema):
        return schema

    def get_paginated_response(self, data):
        response = Response(data)
        response.pagination_meta = {
            "page": self.page.number,
            "limit": self.page.paginator.per_page,
            "total_count": self.page.paginator.count,
            "total_pages": self.page.paginator.num_pages,
            "has_next": self.page.has_next(),
            "next_cursor": None,
        }
        return response


def paginate(
    queryset, params, *, scope, time_field="created_at", id_field="id", salt="core-list-v1"
):
    try:
        page_size = int(params.get("page_size", 20))
        if not 1 <= page_size <= 100:
            raise ValueError()
    except (TypeError, ValueError) as exc:
        raise CoreAPIError(
            "VALIDATION_ERROR", "Số lượng bản ghi mỗi trang (page_size) phải từ 1 đến 100."
        ) from exc
    base_queryset = queryset
    fingerprint = payload_hash({"scope": scope, "order": [time_field, id_field]})
    cursor = params.get("cursor")
    if cursor:
        try:
            cut = signing.loads(cursor, salt=salt, max_age=86400)
            if cut["v"] != 1 or cut["scope"] != fingerprint:
                raise ValueError()
            stamp = parse_datetime(cut["time"])
            if stamp is None:
                raise ValueError()
            queryset = queryset.filter(
                Q(**{time_field + "__lt": stamp})
                | Q(**{time_field: stamp, id_field + "__lt": cut["id"]})
            )
        except (signing.BadSignature, ValueError, TypeError, KeyError) as exc:
            raise CoreAPIError(
                "VALIDATION_ERROR",
                "Vị trí phân trang (cursor) không hợp lệ đối với bộ lọc hiện tại.",
            ) from exc
    rows = list(queryset.order_by("-" + time_field, "-" + id_field)[: page_size + 1])
    has_next = len(rows) > page_size
    rows = rows[:page_size]
    total_count = base_queryset.count() if (cursor or has_next) else len(rows)
    next_cursor = None
    if has_next:
        last = rows[-1]
        next_cursor = signing.dumps(
            {
                "v": 1,
                "scope": fingerprint,
                "time": getattr(last, time_field).isoformat(),
                "id": str(getattr(last, id_field)),
            },
            salt=salt,
            compress=True,
        )
    return rows, {
        "pagination": {
            "total_count": total_count,
            "page_size": page_size,
            "next_cursor": next_cursor,
            "prev_cursor": None,
            "has_next": has_next,
        }
    }
