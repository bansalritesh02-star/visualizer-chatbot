import os
from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

# Two SPA frontends are bundled and served at the same time:
#   /     -> vite-app          (default)
#   /v2   -> assistant-ui-app
DEFAULT_FRONTEND = "vite-app"
V2_FRONTEND = "assistant-ui-app"
V2_PREFIX = "/v2"

RESERVED_PREFIXES = (
    "chat",
    "api",
    "interrupt",
    "permission",
    "resume",
    "health",
    "assets",
)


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
    default_dist = _dist_path(DEFAULT_FRONTEND)
    v2_dist = _dist_path(V2_FRONTEND)

    for name, dist_path in ((DEFAULT_FRONTEND, default_dist), (V2_FRONTEND, v2_dist)):
        if not os.path.exists(dist_path):
            print(f"Warning: dist path not found at {dist_path}", flush=True)
            print(
                f"Make sure to run 'python build_frontend.py' (which builds "
                f"{name} and copies its dist/ into the package) before "
                "packaging/running",
                flush=True,
            )

    print(f"Serving bundled frontend from {DEFAULT_FRONTEND}/dist at /", flush=True)
    print(f"Serving bundled frontend from {V2_FRONTEND}/dist at {V2_PREFIX}", flush=True)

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
