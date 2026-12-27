import httpx
import pytest

from devhub.github import GitHub, GitHubError


async def test_etag_is_sent_and_304_returns_cached_body():
    calls = []

    def handler(request):
        calls.append(request.headers.get("if-none-match"))
        if request.headers.get("if-none-match") == '"v1"':
            return httpx.Response(304, headers={"x-ratelimit-remaining": "4999"})
        return httpx.Response(200, json={"n": 1}, headers={"etag": '"v1"', "x-ratelimit-remaining": "5000"})

    gh = GitHub("t", transport=httpx.MockTransport(handler))
    assert await gh.get("/x", a=1) == {"n": 1}
    assert await gh.get("/x", a=1) == {"n": 1}
    assert calls == [None, '"v1"']
    assert gh.rate_remaining == 4999
    await gh.aclose()


async def test_get_all_follows_next_links_up_to_max_pages():
    def handler(request):
        page = int(request.url.params.get("page", "1"))
        link = f'<https://api.github.com/x?page={page + 1}&per_page=100>; rel="next"'
        return httpx.Response(200, json=[page], headers={"link": link})

    gh = GitHub("t", transport=httpx.MockTransport(handler))
    assert await gh.get_all("/x", max_pages=3) == [1, 2, 3]
    await gh.aclose()


async def test_raw_file_missing_is_none():
    gh = GitHub("t", transport=httpx.MockTransport(lambda r: httpx.Response(404, json={})))
    assert await gh.raw_file("o/r", "nope.md", "abc") is None
    await gh.aclose()


async def test_error_status_raises_with_message():
    gh = GitHub("t", transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"message": "Bad credentials"})))
    with pytest.raises(GitHubError, match="401 Bad credentials"):
        await gh.get("/repos/o/r")
    await gh.aclose()


async def test_no_token_sends_no_authorization_header():
    seen = []
    gh = GitHub("", transport=httpx.MockTransport(lambda r: seen.append(r.headers.get("authorization")) or httpx.Response(200, json={})))
    await gh.get("/x")
    assert seen == [None] and gh.token_configured is False
    await gh.aclose()
