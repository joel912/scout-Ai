import pytest
from app.services.url_policy import validate_public_url


@pytest.mark.asyncio
async def test_blocks_loopback_and_non_http():
    with pytest.raises(ValueError):
        await validate_public_url("http://127.0.0.1")
    with pytest.raises(ValueError):
        await validate_public_url("file:///etc/passwd")
