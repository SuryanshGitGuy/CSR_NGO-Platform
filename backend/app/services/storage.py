from abc import ABC, abstractmethod
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import uuid

from app.core.config import get_settings


_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sanitize_filename(filename: str) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", Path(filename).name).strip("._")
    return cleaned or "file.bin"


def build_object_key(prefix: str, filename: str) -> str:
    safe_prefix = prefix.strip("/")
    safe_name = sanitize_filename(filename)
    unique = uuid.uuid4().hex
    return f"{safe_prefix}/{unique}_{safe_name}" if safe_prefix else f"{unique}_{safe_name}"


@dataclass(frozen=True, slots=True)
class StoredObject:
    storage_backend: str
    file_path: str
    file_sha256: str
    size_bytes: int
    content_type: str
    original_filename: str


class StorageBackend(ABC):
    @abstractmethod
    def save(
        self,
        data: bytes,
        *,
        key: str,
        content_type: str = "application/octet-stream",
        original_filename: str = "file.bin",
    ) -> StoredObject:
        """Persist bytes and return StoredObject metadata including SHA-256."""

    @abstractmethod
    def read(self, file_path: str) -> bytes:
        """Read bytes back from storage."""

    @abstractmethod
    def exists(self, file_path: str) -> bool:
        """Check whether an object exists in storage."""

    @abstractmethod
    def delete(self, file_path: str) -> None:
        """Delete an object from storage if it exists."""


class LocalStorageBackend(StorageBackend):
    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, file_path: str) -> tuple[str, Path]:
        normalized = file_path.lstrip("/")
        if normalized.startswith("uploads/"):
            normalized = normalized[len("uploads/") :]
        target = (self.base_dir / normalized).resolve()
        if not target.is_relative_to(self.base_dir):
            raise ValueError(f"Unsafe storage path rejected: {file_path}")
        return normalized, target

    def save(
        self,
        data: bytes,
        *,
        key: str,
        content_type: str = "application/octet-stream",
        original_filename: str = "file.bin",
    ) -> StoredObject:
        normalized_key, target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        digest = compute_sha256(data)
        return StoredObject(
            storage_backend="local",
            file_path=f"/uploads/{normalized_key}",
            file_sha256=digest,
            size_bytes=len(data),
            content_type=content_type,
            original_filename=original_filename,
        )

    def read(self, file_path: str) -> bytes:
        _, target = self._resolve_key(file_path)
        return target.read_bytes()

    def exists(self, file_path: str) -> bool:
        _, target = self._resolve_key(file_path)
        return target.is_file()

    def delete(self, file_path: str) -> None:
        _, target = self._resolve_key(file_path)
        if target.is_file():
            target.unlink()


class S3StorageBackend(StorageBackend):
    def __init__(
        self,
        *,
        bucket_name: str,
        region: str = "ap-south-1",
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
    ) -> None:
        if not bucket_name:
            raise ValueError("S3_BUCKET_NAME must be configured when STORAGE_BACKEND=s3")
        import boto3  # lazy import so local mode works cleanly without boto3 overhead

        self.bucket_name = bucket_name
        self.client = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
        )

    def save(
        self,
        data: bytes,
        *,
        key: str,
        content_type: str = "application/octet-stream",
        original_filename: str = "file.bin",
    ) -> StoredObject:
        clean_key = key.lstrip("/")
        digest = compute_sha256(data)
        self.client.put_object(
            Bucket=self.bucket_name,
            Key=clean_key,
            Body=data,
            ContentType=content_type,
            Metadata={"sha256": digest, "original_filename": sanitize_filename(original_filename)},
        )
        return StoredObject(
            storage_backend="s3",
            file_path=clean_key,
            file_sha256=digest,
            size_bytes=len(data),
            content_type=content_type,
            original_filename=original_filename,
        )

    def read(self, file_path: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket_name, Key=file_path.lstrip("/"))
        return response["Body"].read()

    def exists(self, file_path: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket_name, Key=file_path.lstrip("/"))
            return True
        except ClientError:
            return False

    def delete(self, file_path: str) -> None:
        self.client.delete_object(Bucket=self.bucket_name, Key=file_path.lstrip("/"))


def get_storage_backend() -> StorageBackend:
    settings = get_settings()
    if settings.STORAGE_BACKEND == "s3":
        return S3StorageBackend(
            bucket_name=settings.S3_BUCKET_NAME,
            region=settings.S3_REGION,
            endpoint_url=settings.S3_ENDPOINT_URL,
            access_key_id=settings.S3_ACCESS_KEY_ID,
            secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        )
    return LocalStorageBackend(settings.STORAGE_LOCAL_DIR)
