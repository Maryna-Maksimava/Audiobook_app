from ab_common.app import create_app

from .routes import router

DESCRIPTION = """Users and sign-in (D6, D29, `docs/web-api.md` §3). Guest sign-in and Google sign-in end in the
same answer: a short access token (JWT, `Authorization: Bearer`) and a refresh token in an HttpOnly cookie.
The gateway checks the access token with `GET /verify` before every call to `library` and sets `X-User-Id`."""


app = create_app("auth", routers=[router], description=DESCRIPTION,
                 tags=[{"name": "sign-in", "description": "guest and Google sign-in, refresh, sign-out"},
                       {"name": "gateway", "description": "token check for the gateway"},
                       {"name": "health", "description": "service check"}])
