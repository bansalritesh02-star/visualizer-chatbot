import os
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

#frontend still uses the vite-app folder.
def setup_frontend(app: FastAPI):
    """Configure FastAPI app to serve Vite frontend and static assets."""
    
    # Get the path to the Vite dist directory
    dist_path = os.path.join(os.path.dirname(__file__), "..", "vite-app", "dist")
    
    if not os.path.exists(dist_path):
        print(f"Warning: dist path not found at {dist_path}")
        print("Make sure to run 'npm run build' in the vite-app directory")
        return
    
    assets_path = os.path.join(dist_path, "assets")
    if os.path.exists(assets_path):
        # Mount static assets (CSS, JS, images, etc.)
        app.mount("/assets", StaticFiles(directory=assets_path), name="assets")
    
    # Serve index.html for any unmatched routes (client-side routing support)
    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        """Serve index.html for all routes except API endpoints."""
        # Skip API routes
        if full_path.startswith(("chat", "interrupt", "permission", "health", "assets")):
            return {"error": "Not found"}, 404
        
        index_path = os.path.join(dist_path, "index.html")
        if os.path.exists(index_path):
            return FileResponse(index_path)
        return {"error": "Frontend not built"}, 404
