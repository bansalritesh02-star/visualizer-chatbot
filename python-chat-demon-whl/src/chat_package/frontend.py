import os
from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

# Two SPA frontends are bundled and served at the same time, at / (first) and
# /v2 (second). CHAT_FRONTEND picks which one is served first:
#   CHAT_FRONTEND=vite-app         -> vite-app at /, assistant-ui-app at /v2 (default)
#   CHAT_FRONTEND=assistant-ui-app -> assistant-ui-app at /, vite-app at /v2
CHAT_FRONTEND_ENV = "CHAT_FRONTEND"
VITE_FRONTEND = "vite-app"
ASSISTANT_UI_FRONTEND = "assistant-ui-app"
ALLOWED_FRONTENDS = (VITE_FRONTEND, ASSISTANT_UI_FRONTEND)
V2_PREFIX = "/v2"

RESERVED_PREFIXES = (
    "chat",
    "api",
    "interrupt",
    "permission",
    "resume",
    "health",
    "assets",
    "workspace",
    "models",
)


def _resolve_frontend_order():
    """Return (first, second) frontend names, first served at /, second at /v2."""
    name = os.environ.get(CHAT_FRONTEND_ENV, VITE_FRONTEND).strip() or VITE_FRONTEND
    if name not in ALLOWED_FRONTENDS:
        print(
            f"Warning: {CHAT_FRONTEND_ENV}={name!r} is not supported "
            f"(expected one of {ALLOWED_FRONTENDS}); falling back to {VITE_FRONTEND}",
            flush=True,
        )
        name = VITE_FRONTEND
    second = ASSISTANT_UI_FRONTEND if name == VITE_FRONTEND else VITE_FRONTEND
    return name, second


def _dist_path(frontend_name: str) -> str:
    return os.path.join(os.path.dirname(__file__), "static", frontend_name, "dist")


def _serve_spa(dist_path: str, rel_path: str, asset_prefix: str = None):
    """Serve a static file from dist_path, falling back to index.html (SPA routing).

    When asset_prefix is set, index.html's absolute references to /assets,
    /favicon.svg and /icons.svg are rewritten to live under that prefix so a
    second frontend can be served from a sub-path without asset collisions.
    """
    if rel_path:
        candidate_path = os.path.normpath(os.path.join(dist_path, rel_path))
        dist_real_path = os.path.realpath(dist_path)
        candidate_real_path = os.path.realpath(candidate_path)
        if (
            os.path.commonpath((dist_real_path, candidate_real_path))
            == dist_real_path
            and os.path.isfile(candidate_real_path)
        ):
            return FileResponse(candidate_real_path)

    index_path = os.path.join(dist_path, "index.html")
    if not os.path.exists(index_path):
        return {"error": "Frontend not built"}, 404

    if asset_prefix:
        with open(index_path, "r", encoding="utf-8") as f:
            html = f.read()
        for asset in ("/assets", "/favicon.svg", "/icons.svg"):
            html = html.replace(f'"{asset}', f'"{asset_prefix}{asset}')
        return HTMLResponse(html)

    return FileResponse(index_path)


def setup_frontend(app: FastAPI):
    """Configure FastAPI app to serve both bundled SPA dists and their static assets."""
    first_frontend, second_frontend = _resolve_frontend_order()
    default_dist = _dist_path(first_frontend)
    v2_dist = _dist_path(second_frontend)

    for name, dist_path in ((first_frontend, default_dist), (second_frontend, v2_dist)):
        if not os.path.exists(dist_path):
            print(f"Warning: dist path not found at {dist_path}", flush=True)
            print(
                f"Make sure to run 'python build_frontend.py' (which builds "
                f"{name} and copies its dist/ into the package) before "
                "packaging/running",
                flush=True,
            )

    print(f"Serving bundled frontend from {first_frontend}/dist at /", flush=True)
    print(f"Serving bundled frontend from {second_frontend}/dist at {V2_PREFIX}", flush=True)

    default_assets_path = os.path.join(default_dist, "assets")
    if os.path.exists(default_assets_path):
        app.mount("/assets", StaticFiles(directory=default_assets_path), name="assets")

    v2_assets_path = os.path.join(v2_dist, "assets")
    if os.path.exists(v2_assets_path):
        app.mount(
            f"{V2_PREFIX}/assets", StaticFiles(directory=v2_assets_path), name="v2-assets"
        )

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        """Serve index.html for all routes except API endpoints."""
        if full_path == "v2" or full_path.startswith("v2/"):
            rel_path = full_path[len("v2"):].lstrip("/")
            return _serve_spa(v2_dist, rel_path, asset_prefix=V2_PREFIX)

        if full_path.startswith(RESERVED_PREFIXES):
            return {"error": "Not found"}, 404

        return _serve_spa(default_dist, full_path)
