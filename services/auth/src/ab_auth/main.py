from ab_common.app import create_app

DESCRIPTION = """Users and sign-in. Only the health check exists yet; sign-in with Google and as a guest
comes with step S5 (`docs/web-api.md` §3, D6, D29)."""

app = create_app("auth", description=DESCRIPTION, tags=[{"name": "health", "description": "service check"}])
