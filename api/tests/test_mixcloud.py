import httpx

from app.mixcloud import fetch_mixes

PAYLOAD = {
    "data": [
        {
            "url": "https://www.mixcloud.com/audioheavymusic/ventana/",
            "name": "ventana",
            "created_time": "2026-12-19T18:00:00Z",
            "audio_length": 1976,
            "tags": [{"name": "Tropical House"}, {"name": "Afro House"}],
        }
    ]
}


def make_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_normalizes():
    def handler(request):
        assert request.url.path == "/audioheavymusic/cloudcasts/"
        return httpx.Response(200, json=PAYLOAD)

    mixes = fetch_mixes("audioheavymusic", client=make_client(handler))
    assert mixes is not None and len(mixes) == 1
    assert mixes[0].slug == "ventana"
    assert mixes[0].genres == ["tropical house", "afro house"]
    assert str(mixes[0].published) == "2026-12-19"


def test_fetch_http_error_returns_none():
    mixes = fetch_mixes("audioheavymusic", client=make_client(lambda r: httpx.Response(503)))
    assert mixes is None


def test_fetch_network_error_returns_none():
    def handler(request):
        raise httpx.ConnectError("down")

    assert fetch_mixes("audioheavymusic", client=make_client(handler)) is None


def test_fetch_bad_payload_returns_none():
    mixes = fetch_mixes(
        "audioheavymusic", client=make_client(lambda r: httpx.Response(200, json={"data": [{}]}))
    )
    assert mixes is None
