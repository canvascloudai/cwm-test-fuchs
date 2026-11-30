from __future__ import annotations

import httpx
import pytest

from adpilot.core.security.ssrf import BlockedURL, FetchFailed, is_public_ip, ssrf_safe_fetch, validate_url


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "0.0.0.0",
        "100.64.0.1",
        "::1",
        "fd00::1",
        "fe80::1",
        "::ffff:127.0.0.1",
        "::ffff:10.0.0.1",
        "2002:7f00:1::1",
        "224.0.0.1",
        "240.0.0.1",
    ],
)
def test_non_public_addresses_blocked(ip: str) -> None:
    assert not is_public_ip(ip)


@pytest.mark.parametrize("ip", ["93.184.215.14", "8.8.8.8", "2606:4700:4700::1111"])
def test_public_addresses_allowed(ip: str) -> None:
    assert is_public_ip(ip)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "gopher://x",
        "http://user:pw@example.com/",
        "http://example.com:8080/",
        "https://example.com:22/",
        "http:///nohost",
    ],
)
def test_url_rules(url: str) -> None:
    with pytest.raises(BlockedURL):
        validate_url(url)


def _resolver(mapping: dict[str, list[str]]):  # type: ignore[no-untyped-def]
    async def resolve(host: str, port: int) -> list[str]:
        return mapping[host]

    return resolve


async def test_dns_to_private_ip_blocked() -> None:
    with pytest.raises(BlockedURL):
        await ssrf_safe_fetch(
            "http://evil.example/", resolver=_resolver({"evil.example": ["93.184.215.14", "10.0.0.5"]})
        )


async def test_pins_ip_keeps_host_and_follows_safe_redirect() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/start":
            return httpx.Response(302, headers={"location": "/page"})
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, content=b"<h1>hi</h1>")

    result = await ssrf_safe_fetch(
        "https://shop.example/start",
        resolver=_resolver({"shop.example": ["93.184.215.14"]}),
        transport=httpx.MockTransport(handler),
    )
    assert result.body == b"<h1>hi</h1>" and result.url == "https://shop.example/page"
    assert all(r.url.host == "93.184.215.14" and r.headers["host"] == "shop.example" for r in seen)
    assert seen[0].extensions["sni_hostname"] == "shop.example"


async def test_redirect_to_metadata_blocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(301, headers={"location": "http://169.254.169.254/latest/meta-data/"})

    with pytest.raises(BlockedURL):
        await ssrf_safe_fetch(
            "http://shop.example/",
            resolver=_resolver({"shop.example": ["93.184.215.14"]}),
            transport=httpx.MockTransport(handler),
        )


async def test_size_and_content_type_limits() -> None:
    def big(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"x" * 2048)

    with pytest.raises(FetchFailed):
        await ssrf_safe_fetch(
            "http://shop.example/",
            max_bytes=1024,
            resolver=_resolver({"shop.example": ["93.184.215.14"]}),
            transport=httpx.MockTransport(big),
        )

    def exe(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "application/octet-stream"}, content=b"MZ")

    with pytest.raises(BlockedURL):
        await ssrf_safe_fetch(
            "http://shop.example/",
            resolver=_resolver({"shop.example": ["93.184.215.14"]}),
            transport=httpx.MockTransport(exe),
        )
