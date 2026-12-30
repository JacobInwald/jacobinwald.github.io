from app import hardcover

API_DATA = {
    "me": [{"username": "reader"}],
    "user_books": [
        {"status_id": 3, "rating": 4.5, "book": {"title": "Piranesi", "pages": 245}},
        {"status_id": 3, "rating": None, "book": {"title": "No Page Count", "pages": None}},
        {"status_id": 2, "rating": None, "book": {"title": "In Progress", "pages": 100}},
        {"status_id": 1, "rating": None, "book": {"title": "Want To Read", "pages": 999}},
    ],
}


def test_falls_back_without_api_key():
    stats = hardcover.fetch_hardcover_stats()
    assert stats == {**hardcover.FALLBACK_STATS, "is_live": False}


def test_summarises_api_response(monkeypatch):
    tokens = []

    def fake_query(token):
        tokens.append(token)
        return API_DATA

    monkeypatch.setattr(hardcover, "HARDCOVER_API_KEY", "Bearer abc")
    monkeypatch.setattr(hardcover, "_query_api", fake_query)

    stats = hardcover.fetch_hardcover_stats()
    assert stats == {
        "username": "reader",
        "books_read_count": 2,
        "pages_read_count": 245,
        "avg_rating": "4.5",
        "currently_reading": [{"title": "In Progress", "pages": 100}],
        "recent_reads": [
            {"title": "Piranesi", "pages": 245, "rating": "4.5"},
            {"title": "No Page Count", "pages": None, "rating": "N/A"},
        ],
        "is_live": True,
    }

    hardcover.fetch_hardcover_stats()
    assert tokens == ["abc"]  # second call is served from the cache


def test_falls_back_when_api_fails(monkeypatch):
    def failing_query(token):
        raise TimeoutError

    monkeypatch.setattr(hardcover, "HARDCOVER_API_KEY", "abc")
    monkeypatch.setattr(hardcover, "_query_api", failing_query)

    stats = hardcover.fetch_hardcover_stats()
    assert stats == {**hardcover.FALLBACK_STATS, "is_live": False}
