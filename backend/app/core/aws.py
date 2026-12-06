from functools import lru_cache

import boto3
from botocore.config import Config

from app.core.config import settings


@lru_cache(maxsize=1)
def get_aws_session() -> boto3.Session:
    """Create a cached boto3 Session using the configured region and optional profile."""
    session_kwargs: dict[str, str] = {"region_name": settings.aws_region}
    if settings.aws_profile:
        session_kwargs["profile_name"] = settings.aws_profile
    return boto3.Session(**session_kwargs)


def build_s3_client_config() -> Config:
    """Build botocore Config enforcing SigV4 signing and regional us-east-1 endpoints."""
    return Config(
        signature_version="s3v4",
        s3={"us_east_1_regional_endpoint": "regional"},
        retries={"total_max_attempts": 5, "mode": "adaptive"},
        connect_timeout=5,
        read_timeout=30,
        max_pool_connections=50,
    )


@lru_cache(maxsize=1)
def get_s3_client():
    """Return a shared, thread-safe S3 client with SigV4 signing and regional endpoint."""
    region = settings.effective_s3_region
    endpoint_url = (
        None
        if region.startswith(("cn-", "us-gov-"))
        else f"https://s3.{region}.amazonaws.com"
    )
    return get_aws_session().client(
        "s3",
        region_name=region,
        endpoint_url=endpoint_url,
        config=build_s3_client_config(),
    )


@lru_cache(maxsize=1)
def get_bedrock_runtime_client():
    """Return a shared, thread-safe bedrock-runtime client for model inference."""
    config = Config(
        retries={"total_max_attempts": 5, "mode": "adaptive"},
        connect_timeout=5,
        read_timeout=120,
        max_pool_connections=50,
    )
    return get_aws_session().client("bedrock-runtime", config=config)
