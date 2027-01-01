import pytest
from app.services.url_policy import same_site, validate_public_url


def test_same_site_does_not_follow_links_to_other_hosts_or_subdomains():
    assert same_site("https://dequeuniversity.com/demo/mars/", "https://dequeuniversity.com/")
    assert not same_site("https://dequeuniversity.com/demo/mars/", "https://www.deque.com/legal/")


@pytest.mark.asyncio
async def test_blocks_loopback_and_non_http():
    with pytest.raises(ValueError):
        await validate_public_url("http://127.0.0.1")
    with pytest.raises(ValueError):
        await validate_public_url("file:///etc/passwd")
