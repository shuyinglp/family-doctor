import hashlib
import uuid
from pathlib import Path

from fastapi import UploadFile

from ..config import UPLOAD_DIR


def save_upload(upload: UploadFile) -> tuple[str, str]:
    content = upload.file.read()
    file_hash = hashlib.sha256(content).hexdigest()
    suffix = Path(upload.filename or "report").suffix.lower()
    name = f"{uuid.uuid4().hex}{suffix}"
    target = UPLOAD_DIR / name
    target.write_bytes(content)
    return name, file_hash


def remove_file(relative_name: str) -> None:
    path = UPLOAD_DIR / relative_name
    if path.exists():
        path.unlink()
