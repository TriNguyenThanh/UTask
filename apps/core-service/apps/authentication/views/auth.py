"""HTTP endpoints for login, current user, JWT refresh and key discovery."""

from dj_rest_auth.app_settings import api_settings
from dj_rest_auth.jwt_auth import get_refresh_view
from dj_rest_auth.views import LoginView as RestAuthLoginView
from django.http import JsonResponse
from django.middleware.csrf import get_token, rotate_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema, extend_schema_view, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import UntypedToken

from apps.authentication.adapters.session_tokens import active_public_jwk
from apps.authentication.serializers.auth import SessionRefreshSerializer
from common.authentication import CoreJWTAuthentication
from common.parsers import StrictJSONParser


class JWKSView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    @extend_schema(
        auth=[],
        responses={
            200: {
                "type": "object",
                "properties": {"keys": {"type": "array", "items": {"type": "object"}}},
            }
        },
    )
    def get(self, _request):
        response = JsonResponse({"keys": [active_public_jwk()]})
        response["Cache-Control"] = "public, max-age=300"
        return response


jwks = JWKSView.as_view()


@extend_schema(
    responses=inline_serializer("CSRFData", fields={"csrf_token": serializers.CharField()})
)
@ensure_csrf_cookie
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def csrf(request):
    """Bootstrap Django CSRF for browser clients without visiting Swagger."""
    response = Response({"csrf_token": get_token(request)})
    response["Cache-Control"] = "no-store"
    return response


@extend_schema_view(post=extend_schema(responses=api_settings.JWT_SERIALIZER))
@method_decorator(ensure_csrf_cookie, name="dispatch")
class LoginView(RestAuthLoginView):
    """Anonymous login must work even when the client still carries a revoked Bearer."""

    success_message = "Đăng nhập thành công."

    authentication_classes = []
    parser_classes = [StrictJSONParser]

    def get_authenticate_header(self, request):
        return CoreJWTAuthentication().authenticate_header(request)

    def get_response(self):
        response = super().get_response()
        rotate_token(self.request)
        response["Cache-Control"] = "no-store"
        return response


@extend_schema_view(
    post=extend_schema(
        responses=inline_serializer(
            "RefreshData",
            fields={
                "access": serializers.CharField(),
                "access_expiration": serializers.DateTimeField(),
            },
        )
    )
)
class SessionRefreshView(get_refresh_view()):
    success_message = "Gia hạn phiên đăng nhập thành công."
    serializer_class = SessionRefreshSerializer
    throttle_scope = "dj_rest_auth"

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        cookie = response.cookies.get("refresh_token")
        if response.status_code == 200 and cookie:
            from time import time

            from django.utils.http import http_date

            expiration = UntypedToken(cookie.value)["exp"]
            cookie["expires"] = http_date(expiration)
            cookie["max-age"] = max(0, int(expiration - time()))
        return response
