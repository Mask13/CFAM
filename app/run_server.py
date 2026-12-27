import os
import sys

import uvicorn

# Add the parent directory to sys.path to allow importing from dnd package
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    reload_enabled = os.getenv("RELOAD", "1").lower() not in ("0", "false", "no")

    print("Starting DnD Engine API server...")
    print(f"  - App / UI:   http://{host}:{port}/")
    print(f"  - Swagger UI: http://{host}:{port}/docs")
    print(f"  - ReDoc:      http://{host}:{port}/redoc")
    print("\nPress Ctrl+C to stop the server")
    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=reload_enabled,
        app_dir=os.path.dirname(os.path.abspath(__file__)),
    )