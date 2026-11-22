import os


def main() -> None:
    """Entry point for `uv run aeroid-app`: starts the web server.

    With AEROID_FRONTEND_DIR set (the one-container Cloud Run image) the server also
    serves the built React pages; see site.py. Otherwise it serves the API alone.
    """
    import uvicorn

    target = "aeroid_app.site:app" if os.getenv("AEROID_FRONTEND_DIR") else "aeroid_app.api:app"
    uvicorn.run(
        target,
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
    )
