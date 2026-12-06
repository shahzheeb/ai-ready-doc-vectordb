import asyncio
import re
from io import BytesIO
from pathlib import PurePosixPath

from botocore.exceptions import BotoCoreError, ClientError

from app.core.aws import get_s3_client
from app.core.config import settings


def sanitize_filename(filename: str) -> str:
    """Return a safe basename for S3 object keys and HTTP Content-Disposition headers."""
    base = PurePosixPath(filename.replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "document.pdf"


def build_s3_key(document_id: str, filename: str) -> str:
    """Build a deterministic S3 object key under the configured prefix."""
    safe_name = sanitize_filename(filename)
    return f"{settings.normalized_s3_prefix}{document_id}/{safe_name}"


class StorageService:
    """Handles PDF object persistence and presigned URL generation on Amazon S3."""

    def __init__(self, s3_client=None, bucket_name: str | None = None) -> None:
        self._client = s3_client
        self._bucket_override = bucket_name

    @property
    def client(self):
        return self._client or get_s3_client()

    @property
    def bucket(self) -> str:
        bucket = self._bucket_override or settings.s3_bucket_name
        if not bucket:
            raise ValueError("S3_BUCKET_NAME is not configured")
        return bucket

    def _upload_bytes_sync(self, data: bytes, s3_key: str, content_type: str) -> None:
        extra_args: dict[str, str] = {"ContentType": content_type}
        if settings.s3_sse_algorithm:
            extra_args["ServerSideEncryption"] = settings.s3_sse_algorithm
        with BytesIO(data) as buf:
            self.client.upload_fileobj(buf, self.bucket, s3_key, ExtraArgs=extra_args)

    async def upload_pdf(
        self, data: bytes, s3_key: str, content_type: str = "application/pdf"
    ) -> None:
        """Upload raw PDF bytes to S3 using managed transfer."""
        await asyncio.to_thread(self._upload_bytes_sync, data, s3_key, content_type)

    def _download_bytes_sync(self, s3_key: str) -> bytes:
        with BytesIO() as buf:
            self.client.download_fileobj(self.bucket, s3_key, buf)
            return buf.getvalue()

    async def download_pdf(self, s3_key: str) -> bytes:
        """Download raw PDF bytes from S3 using managed transfer."""
        return await asyncio.to_thread(self._download_bytes_sync, s3_key)

    def _delete_sync(self, s3_key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=s3_key)

    async def delete_pdf(self, s3_key: str) -> None:
        """Delete a PDF object from S3."""
        await asyncio.to_thread(self._delete_sync, s3_key)

    def _generate_presigned_view_url_sync(
        self, s3_key: str, filename: str, expires_in: int = 3600
    ) -> str:
        safe_name = sanitize_filename(filename)
        return self.client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": s3_key,
                "ResponseContentType": "application/pdf",
                "ResponseContentDisposition": f'inline; filename="{safe_name}"',
            },
            ExpiresIn=expires_in,
        )

    async def generate_presigned_view_url(
        self, s3_key: str, filename: str, expires_in: int = 3600
    ) -> str:
        """Generate a short-lived presigned GET URL for inline browser PDF viewing."""
        return await asyncio.to_thread(
            self._generate_presigned_view_url_sync, s3_key, filename, expires_in
        )

    def _check_bucket_sync(self) -> tuple[bool, str]:
        if not (self._bucket_override or settings.s3_bucket_name):
            return False, "unconfigured"
        try:
            self.client.head_bucket(Bucket=self.bucket)
            return True, "ok"
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "ClientError")
            return False, f"error:{code}"
        except BotoCoreError as exc:
            return False, f"error:{type(exc).__name__}"

    async def check_bucket(self) -> tuple[bool, str]:
        """Verify S3 bucket accessibility for health checks."""
        return await asyncio.to_thread(self._check_bucket_sync)


storage_service = StorageService()
