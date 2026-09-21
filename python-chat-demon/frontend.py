import os
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# Which SPA dist/ to serve from the monorepo root.
#   CHAT_FRONTEND=vite-app            (default)
#   CHAT_FRONTEND=assistant-ui-app
CHAT_FRONTEND_ENV = "CHAT_FRONTEND"
ALLOWED_FRONTENDS = ("vite-app", "assistant-ui-app")


def _resolve_frontend_name() -> str:
    name = os.environ.get(CHAT_FRONTEND_ENV, "vite-app").strip() or "vite-app"
    if name not in ALLOWED_FRONTENDS:
        print(
            f"Warning: {CHAT_FRONTEND_ENV}={name!r} is not supported "
            f"(expected one of {ALLOWED_FRONTENDS}); falling back to vite-app",
            flush=True,
        )
        return "vite-app"
    return name


def setup_frontend(app: FastAPI):
    """Configure FastAPI app to serve the selected SPA dist and static assets."""
    frontend_name = _resolve_frontend_name()
    dist_path = os.path.join(os.path.dirname(__file__), "..", frontend_name, "dist")

    if not os.path.exists(dist_path):
        print(f"Warning: dist path not found at {dist_path}", flush=True)
        print(
            f"Make sure to run 'npm run build' in the {frontend_name} directory "
            f"(or set {CHAT_FRONTEND_ENV} to a built frontend)",
            flush=True,
        )
        return

    print(f"Serving bundled frontend from {frontend_name}/dist", flush=True)

    assets_path = os.path.join(dist_path, "assets")
    if os.path.exists(assets_path):
        app.mount("/assets", StaticFiles(directory=assets_path), name="assets")

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        """Serve index.html for all routes except API endpoints."""
        if full_path.startswith(
            ("chat", "api", "interrupt", "permission", "resume", "health", "assets")
        ):
            return {"error": "Not found"}, 404

        if full_path:
            candidate_path = os.path.normpath(os.path.join(dist_path, full_path))
            dist_real_path = os.path.realpath(dist_path)
            candidate_real_path = os.path.realpath(candidate_path)
            if (
                os.path.commonpath((dist_real_path, candidate_real_path))
                == dist_real_path
                and os.path.isfile(candidate_real_path)
            ):
                return FileResponse(candidate_real_path)

        index_path = os.path.join(dist_path, "index.html")
        if os.path.exists(index_path):
            return FileResponse(index_path)
        return {"error": "Frontend not built"}, 404
