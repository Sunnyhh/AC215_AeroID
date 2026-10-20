import os


def main() -> None:
    """Entry point for `uv run aeroid-app`: starts the web server."""
    import uvicorn

    uvicorn.run(
        "aeroid_app.api:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
    )
