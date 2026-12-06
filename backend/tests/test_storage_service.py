from io import BytesIO
from unittest.mock import MagicMock

import boto3
from botocore.exceptions import ClientError

from app.core.aws import build_s3_client_config
from app.core.config import settings
from app.services.storage_service import StorageService, build_s3_key, sanitize_filename


def test_sanitize_and_s3_key() -> None:
    assert sanitize_filename("../../My Report (Final).pdf") == "My_Report_Final_.pdf"
    key = build_s3_key("doc-123", "report 1.pdf")
    assert key.endswith("doc-123/report_1.pdf")


async def test_storage_upload_download_delete_and_presign() -> None:
    mock_client = MagicMock()

    def fake_download(bucket, key, buf: BytesIO) -> None:
        buf.write(b"%PDF-1.4 sample")

    mock_client.download_fileobj.side_effect = fake_download
    mock_client.generate_presigned_url.return_value = "https://s3.example.com/presigned"

    service = StorageService(s3_client=mock_client, bucket_name="test-bucket")

    await service.upload_pdf(b"%PDF-1.4 sample", "documents/id/sample.pdf")
    mock_client.upload_fileobj.assert_called_once()
    _, call_args, call_kwargs = mock_client.upload_fileobj.mock_calls[0]
    assert call_args[1] == "test-bucket"
    assert call_args[2] == "documents/id/sample.pdf"
    assert call_kwargs["ExtraArgs"]["ContentType"] == "application/pdf"

    downloaded = await service.download_pdf("documents/id/sample.pdf")
    assert downloaded == b"%PDF-1.4 sample"

    url = await service.generate_presigned_view_url("documents/id/sample.pdf", "my file.pdf")
    assert url == "https://s3.example.com/presigned"

    await service.delete_pdf("documents/id/sample.pdf")
    mock_client.delete_object.assert_called_once_with(
        Bucket="test-bucket", Key="documents/id/sample.pdf"
    )


async def test_storage_check_bucket_handles_client_error() -> None:
    mock_client = MagicMock()
    mock_client.head_bucket.side_effect = ClientError(
        {"Error": {"Code": "404", "Message": "Not Found"}}, "HeadBucket"
    )
    service = StorageService(s3_client=mock_client, bucket_name="missing-bucket")

    ok, status = await service.check_bucket()
    assert ok is False
    assert status == "error:404"


async def test_s3_presigned_url_uses_sigv4(monkeypatch) -> None:
    cfg = build_s3_client_config()
    assert cfg.signature_version == "s3v4"

    monkeypatch.setattr(settings, "s3_region", "us-east-2")
    assert settings.effective_s3_region == "us-east-2"

    s3_client = boto3.client(
        "s3",
        region_name=settings.effective_s3_region,
        endpoint_url=f"https://s3.{settings.effective_s3_region}.amazonaws.com",
        aws_access_key_id="test-key",
        aws_secret_access_key="test-secret",
        config=cfg,
    )
    service = StorageService(s3_client=s3_client, bucket_name="test-bucket")

    url = await service.generate_presigned_view_url("documents/1/test.pdf", "test.pdf")
    assert "X-Amz-Algorithm=AWS4-HMAC-SHA256" in url
    assert "s3.us-east-2.amazonaws.com" in url
