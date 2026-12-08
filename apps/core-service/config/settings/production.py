import logging

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

if not SECRET_KEY:  # noqa: F405
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY in production.")

_ALLOW_DEFAULT_LOGIN_ENV = "IDENTITY_ALLOW_EMAIL_DEFAULT_PASSWORD"
if not IDENTITY_REQUIRE_EMAIL_ACTIVATION:  # noqa: F405
    if not IDENTITY_ALLOW_EMAIL_DEFAULT_PASSWORD:  # noqa: F405
        raise ImproperlyConfigured(
            "Set IDENTITY_REQUIRE_EMAIL_ACTIVATION to true in production, "
            f"or explicitly enable {_ALLOW_DEFAULT_LOGIN_ENV}."
        )
    logging.getLogger("core.security").warning(
        "IDENTITY_REQUIRE_EMAIL_ACTIVATION is disabled in production via explicit %s override.",
        _ALLOW_DEFAULT_LOGIN_ENV,
    )

DEBUG = False
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
