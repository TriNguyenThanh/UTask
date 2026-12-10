"""Cached, throttled public OpenAPI schema view excluding internal S2S definitions."""

from copy import deepcopy

from django.conf import settings
from django.core.cache import cache
from drf_spectacular.views import SpectacularAPIView
from rest_framework.response import Response


class PublicSpectacularAPIView(SpectacularAPIView):
    """Serve public OpenAPI documents with rate limiting and short-lived schema caching."""

    authentication_classes = []
    permission_classes = []
    throttle_scope = "openapi_docs"

    def _get_version_parameter(self, request):
        return None

    def _get_schema_response(self, request):
        allowed_langs = {code for code, _ in settings.LANGUAGES}
        requested_lang = request.GET.get("lang")
        lang = (
            requested_lang
            if settings.USE_I18N and requested_lang in allowed_langs
            else settings.LANGUAGE_CODE
        )
        cache_key = f"public-openapi:{self.urlconf}:{lang}"
        schema = None if settings.DEBUG else cache.get(cache_key)
        if schema is None:
            generator = self.generator_class(
                urlconf=self.urlconf, api_version=self.api_version, patterns=self.patterns
            )
            schema = generator.get_schema(request=request, public=self.serve_public)
            if not settings.DEBUG:
                cache.set(cache_key, deepcopy(schema), timeout=60)
        return Response(
            data=deepcopy(schema),
            headers={
                "Content-Disposition": f'inline; filename="{self._get_filename(request, None)}"',
                "Cache-Control": "no-cache" if settings.DEBUG else "public, max-age=60",
            },
        )
