"""One-container deployment: the built React pages and the API from the same server.

Locally (docker compose) the pages are served by the frontend container's Nginx, which
forwards /api/* to this backend. On Cloud Run there is one container, so this module
does Nginx's job:

  /api/...                      -> the API (api.py), exactly as Nginx forwards it
  /health, /docs, /openapi.json -> the API as well, so the documented addresses keep working
  a file that exists            -> that file (JavaScript, CSS, fonts, favicon)
  anything else                 -> index.html; React then shows the page for that address
                                   (/hangar, /contribute, ...)

It is only used when AEROID_FRONTEND_DIR points at the built pages (see Dockerfile.cloudrun
and __init__.py). Without it the backend serves the API alone, as before.
"""

import os
from pathlib import Path

from starlette.responses import FileResponse, PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

API_PREFIX = "/api"
API_ROOT_PATHS = {"/health", "/docs", "/openapi.json", "/redoc"}


def create_site(api: ASGIApp, frontend_dir: Path) -> ASGIApp:
    """Wrap the API so the same server also serves the built pages in `frontend_dir`."""
    root = frontend_dir.resolve()
    index = root / "index.html"
    if not index.is_file():
        raise FileNotFoundError(f"AEROID_FRONTEND_DIR={frontend_dir} has no index.html")

    async def site(scope: Scope, receive: Receive, send: Send) -> None:
        # Startup and shutdown events go to the API, so the model still loads at startup.
        if scope["type"] != "http":
            await api(scope, receive, send)
            return

        path: str = scope["path"]
        if path == API_PREFIX or path.startswith(API_PREFIX + "/"):
            # Tell the API it is mounted under /api; it then matches /api/predict as /predict.
            await api({**scope, "root_path": scope.get("root_path", "") + API_PREFIX}, receive, send)
            return
        if path in API_ROOT_PATHS:
            await api(scope, receive, send)
            return

        if scope["method"] not in ("GET", "HEAD"):
            await PlainTextResponse("Not found", status_code=404)(scope, receive, send)
            return

        # A real file is served as it is; `relative_to` rejects paths that climb out of the folder.
        target = (root / path.lstrip("/")).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            target = index
        if not target.is_file():
            target = index
        await FileResponse(target)(scope, receive, send)

    return site


def _build() -> ASGIApp:
    from aeroid_app.api import app as api

    frontend_dir = os.environ.get("AEROID_FRONTEND_DIR")
    return create_site(api, Path(frontend_dir)) if frontend_dir else api


app = _build()
