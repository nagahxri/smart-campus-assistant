"""Start the dev server: `uv run python -m app` (used by scripts/run.*).

Reads HOST, PORT and APP_ENV from .env, so the same command works on
macOS, Linux and Windows without shell-specific variable syntax.
"""

import uvicorn

from app.core.config import PROJECT_ROOT, get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        reload=settings.app_env == "development",
        reload_dirs=[str(PROJECT_ROOT / "app")],
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
