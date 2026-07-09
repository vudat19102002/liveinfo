from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from src.core.config import settings
from src.core.logging_config import configure_logging
from src.ops.router import router as ops_router
from src.fields.router import router as fields_router
from src.packages.router import router as packages_router
from src.publishes.router import router as publishes_router
from src.reviews.router import router as reviews_router
from src.settings.router import router as settings_router
from src.web.ui_router import router as ui_router

configure_logging()

app = FastAPI(title=settings.app_name)
app.include_router(packages_router)
app.include_router(fields_router)
app.include_router(reviews_router)
app.include_router(publishes_router)
app.include_router(ops_router)
app.include_router(settings_router)
app.include_router(ui_router)


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse(url="/ui/ops", status_code=307)


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    return {"status": "ok"}
