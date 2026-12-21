import os

import uvicorn

if __name__ == "__main__":
    port = int(os.getenv("PORT", 7860))
    # Enable reload only in local development (when not in production/deployment environments)
    is_production = (
        os.getenv("SPACE_ID") is not None or
        os.getenv("RAILWAY_ENVIRONMENT") is not None or
        os.getenv("ENVIRONMENT") == "production"
    )
    reload = not is_production
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=reload)
