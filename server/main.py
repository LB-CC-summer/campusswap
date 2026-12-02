from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from config import settings
from core.errors import register_exception_handlers
from core.response import ok
from db.session import SessionLocal
from modules.auth.router import router as auth_router
from modules.campus.router import router as campus_router
from modules.category.router import router as category_router
from modules.users.router import router as users_router

app = FastAPI(title="CampusSwap", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.include_router(auth_router)
app.include_router(campus_router)
app.include_router(category_router)
app.include_router(users_router)


def _db_ping() -> str:
    """最佳连通性探测：数据库不可用时 health 仍返回 200，db 字段标 degraded。"""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        return "degraded"
    finally:
        db.close()


@app.get("/health")
def health():
    return ok({"status": "ok", "db": _db_ping()})
