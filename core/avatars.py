"""Validation and storage helpers for profile photos."""

import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
AVATAR_ROOT = BASE_DIR / "uploads" / "avatars"

MAX_AVATAR_BYTES = 2 * 1024 * 1024

ALLOWED_AVATAR_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

ALLOWED_AVATAR_LABEL = "PNG, JPG or JPEG"


def _signature_matches(extension: str, data: bytes) -> bool:
    if extension == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")

    if extension in {".jpg", ".jpeg"}:
        return data.startswith(b"\xff\xd8\xff")

    return False


def validate_avatar(filename: str | None, data: bytes) -> tuple[str, str]:
    """Return ``(extension, content_type)`` for a valid profile photo."""

    extension = Path(filename or "").suffix.lower()

    if extension not in ALLOWED_AVATAR_TYPES:
        raise ValueError(
            f"Unsupported photo type. Allowed formats: {ALLOWED_AVATAR_LABEL}."
        )

    if not data:
        raise ValueError("Choose a photo to upload.")

    if len(data) > MAX_AVATAR_BYTES:
        raise ValueError("Profile photos must be 2 MB or smaller.")

    if not _signature_matches(extension, data):
        raise ValueError(
            "The uploaded photo does not match its file type. "
            f"Allowed formats: {ALLOWED_AVATAR_LABEL}."
        )

    return extension, ALLOWED_AVATAR_TYPES[extension]


def save_avatar(user_id: int, filename: str | None, data: bytes) -> dict:
    extension, content_type = validate_avatar(filename, data)

    AVATAR_ROOT.mkdir(parents=True, exist_ok=True)

    stored_name = f"{int(user_id)}-{uuid.uuid4().hex}{extension}"
    path = AVATAR_ROOT / stored_name
    path.write_bytes(data)

    return {
        "storage_path": f"avatars/{stored_name}",
        "content_type": content_type,
        "file_size": len(data),
    }


def resolve_avatar_path(storage_path: str) -> Path:
    uploads_root = (BASE_DIR / "uploads").resolve()
    candidate = (uploads_root / storage_path).resolve()

    if candidate != uploads_root and uploads_root not in candidate.parents:
        raise ValueError("Invalid avatar path.")

    return candidate


def delete_avatar(storage_path: str | None) -> None:
    if not storage_path:
        return

    try:
        path = resolve_avatar_path(storage_path)
    except ValueError:
        return

    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass


def avatar_media_type(storage_path: str) -> str:
    extension = Path(storage_path).suffix.lower()
    return ALLOWED_AVATAR_TYPES.get(extension, "application/octet-stream")
