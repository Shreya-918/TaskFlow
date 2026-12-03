import io
import re
import uuid
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_ROOT = BASE_DIR / "uploads" / "task_submissions"

MAX_UPLOAD_BYTES = 10 * 1024 * 1024

ALLOWED_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

ALLOWED_EXTENSIONS_LABEL = "PDF, DOCX, PNG, JPG or JPEG"


def sanitize_filename(filename: str | None) -> str:
    name = Path(filename or "").name
    name = name.replace("\x00", "").strip()
    name = re.sub(r"[\r\n\t]+", " ", name)
    name = re.sub(r"[^A-Za-z0-9._ ()\-]", "_", name)
    name = name.strip(" .")

    if not name:
        name = "attachment"

    return name[:255]


def _valid_docx(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return False

    return (
        "[Content_Types].xml" in names
        and "word/document.xml" in names
    )


def _signature_matches(extension: str, data: bytes) -> bool:
    if extension == ".pdf":
        return data.startswith(b"%PDF-")

    if extension == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")

    if extension in {".jpg", ".jpeg"}:
        return data.startswith(b"\xff\xd8\xff")

    if extension == ".docx":
        return data.startswith(b"PK\x03\x04") and _valid_docx(data)

    return False


def validate_upload(
    filename: str | None,
    data: bytes,
) -> tuple[str, str, str]:
    """Validate an upload and return (safe name, extension, content type)."""

    safe_name = sanitize_filename(filename)
    extension = Path(safe_name).suffix.lower()

    if extension not in ALLOWED_TYPES:
        raise ValueError(
            f"Unsupported file type. Allowed formats: {ALLOWED_EXTENSIONS_LABEL}."
        )

    if not data:
        raise ValueError("The uploaded file is empty.")

    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("The uploaded file must be 10 MB or smaller.")

    if not _signature_matches(extension, data):
        raise ValueError(
            "The uploaded file does not match its file type. "
            f"Allowed formats: {ALLOWED_EXTENSIONS_LABEL}."
        )

    return safe_name, extension, ALLOWED_TYPES[extension]


def save_upload(task_id: int, filename: str | None, data: bytes) -> dict:
    safe_name, extension, content_type = validate_upload(filename, data)

    folder = UPLOAD_ROOT / f"task_{int(task_id)}"
    folder.mkdir(parents=True, exist_ok=True)

    stored_name = f"{uuid.uuid4().hex}{extension}"
    path = folder / stored_name
    path.write_bytes(data)

    return {
        "original_filename": safe_name,
        "storage_path": path.relative_to(UPLOAD_ROOT).as_posix(),
        "content_type": content_type,
        "file_size": len(data),
    }


def resolve_storage_path(storage_path: str) -> Path:
    root = UPLOAD_ROOT.resolve()
    candidate = (root / storage_path).resolve()

    if candidate != root and root not in candidate.parents:
        raise ValueError("Invalid attachment path.")

    return candidate


def delete_stored_file(storage_path: str) -> None:
    try:
        path = resolve_storage_path(storage_path)
    except ValueError:
        return

    try:
        if path.is_file():
            path.unlink()
        parent = path.parent
        if parent != UPLOAD_ROOT.resolve() and parent.is_dir():
            parent.rmdir()
    except OSError:
        pass
