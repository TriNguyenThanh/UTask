from notifications.configuration import validate_production

from . import base as _base

globals().update({k: v for k, v in vars(_base).items() if k.isupper()})

validate_production(globals())
