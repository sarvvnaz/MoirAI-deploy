from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database.db_setup import Base, engine
from app.config import CORS_ORIGINS, FLUTTER_WEB_DIR, REMINDERS_DIR, STATIC_DIR
from app.routers import auth, eft, events, extension
from app.routers.participant import router as participant_router
from app.routers.study import router as study_router
from app.routers.research import router as research_router
from fastapi.staticfiles import StaticFiles
# Ensure tables exist in dev
Base.metadata.create_all(bind=engine)

app = FastAPI(title="moirai Research Backend")
# CORS is mainly for local frontend development. The deployed frontend and API
# share one origin, so production requests do not require CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 🔹 APIs live under /api/...
app.include_router(extension.router)
app.include_router(auth.router)
app.include_router(eft.router)
app.include_router(events.router)
app.include_router(participant_router)
app.include_router(study_router)
app.include_router(research_router)

# Mutable reminder images live on the persistent disk. Register this more
# specific mount before the general bundled-static mount.
app.mount(
    "/static/reminders",
    StaticFiles(directory=str(REMINDERS_DIR)),
    name="reminders",
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/health")
def health():
    return {"status": "ok"}


# The Docker build places Flutter's release files in Backend/web. This mount is
# intentionally last so it cannot intercept /api, /static, or /health.
if FLUTTER_WEB_DIR.exists():
    app.mount(
        "/",
        StaticFiles(directory=str(FLUTTER_WEB_DIR), html=True),
        name="flutter-web",
    )
else:
    @app.get("/")
    def frontend_not_built():
        return {
            "status": "backend-ready",
            "message": "Build Flutter Web and place it in Backend/web.",
        }
