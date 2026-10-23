import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

app = FastAPI()


from backend.api import api_router

app.include_router(api_router)


# Paths are resolved from this file rather than the working directory, so the
# app can be launched from anywhere.
PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
LEGACY_FRONTEND = os.path.join(PROJECT_ROOT, "frontend")
VUE_FRONTEND = os.path.join(PROJECT_ROOT, "frontend_vue", "dist")


# The original frontend stays reachable at /legacy while the Vue app is built out.
app.mount(
    "/legacy",
    StaticFiles(directory=LEGACY_FRONTEND, html=True),
    name="legacy",
)

# The Vue app owns the root. `dist/` is a build artefact and is gitignored, so
# it will be missing on a fresh clone - fail loudly with the fix rather than
# silently serving something else.
if not os.path.isdir(VUE_FRONTEND):
    raise RuntimeError(
        f"{VUE_FRONTEND} does not exist. "
        f"Build it first: cd frontend_vue && npm install && npm run build"
    )

app.mount("/", StaticFiles(directory=VUE_FRONTEND, html=True), name="frontend")
