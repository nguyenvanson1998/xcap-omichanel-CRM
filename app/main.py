from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import auth, conversations, demo, risk, webhooks

app = FastAPI(
    title="XCAP Omni-channel Chat CRM",
    version="0.1.0",
    description="Backend API for KOC/KOL booking conversation CRM case study.",
)

app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(webhooks.router)
app.include_router(risk.router)
app.include_router(demo.router)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.api_route("/demo", methods=["GET", "HEAD"], include_in_schema=False)
def demo_page() -> RedirectResponse:
    return RedirectResponse(url="/static/demo.html")
