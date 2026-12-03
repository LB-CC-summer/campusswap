import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile

from core.response import BizError, ok
from core.security import get_current_user
from models.user import User

router = APIRouter(tags=["upload"])

# server/uploads：与 main.py 里 StaticFiles 挂载的目录保持一致
UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"
MAX_BYTES = 5 * 1024 * 1024
ALLOWED = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


@router.post("/api/upload")
async def upload_image(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """图片上传：限 5MB、仅 jpg/png/webp，返回可直接访问的 URL。

    课程项目落本地目录；换对象存储时只改这一段。
    """
    ext = ALLOWED.get((file.content_type or "").lower())
    if ext is None:
        raise BizError(400, "仅支持 jpg / png / webp 格式", "INVALID_PARAM")

    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise BizError(400, "图片不能超过 5MB", "INVALID_PARAM")
    if not data:
        raise BizError(400, "文件为空", "INVALID_PARAM")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    (UPLOAD_DIR / filename).write_bytes(data)

    base = str(request.base_url).rstrip("/")
    return ok({"url": f"{base}/uploads/{filename}", "path": f"/uploads/{filename}"})
