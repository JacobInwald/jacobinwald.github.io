import json
import re
import shutil

import pytest
from fastapi.testclient import TestClient

from app import utils
from app.config import DATA_DIR
from editor import server

BASE_URL = "http://127.0.0.1:8001"


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Work on a copy, so tests never touch the real content."""
    copy = tmp_path / "data"
    shutil.copytree(DATA_DIR, copy)
    for module in (server, utils):
        monkeypatch.setattr(module, "DATA_DIR", copy)
        monkeypatch.setattr(module, "POSTS_DIR", copy / "posts")
    return copy


@pytest.fixture
def client(data_dir):
    return TestClient(server.app, base_url=BASE_URL, headers={"Origin": BASE_URL})


def test_saving_unchanged_content_keeps_it_the_same(client):
    before = client.get("/edit/api/content").json()
    for name, item in before["data"].items():
        assert client.put(f"/edit/api/data/{name}", json=item).status_code == 200
    for post in before["posts"]:
        assert client.put(f"/edit/api/posts/{post['slug']}", json=post).status_code == 200

    after = client.get("/edit/api/content").json()
    for name, item in before["data"].items():
        assert after["data"][name]["data"] == item["data"]
    for old, new in zip(before["posts"], after["posts"], strict=True):
        assert (new["meta"], new["body"]) == (old["meta"], old["body"])


def test_article_lifecycle(client):
    post = client.post("/edit/api/posts", json={"title": "Hello, World!"}).json()
    assert post["slug"] == "hello-world"
    assert client.post("/edit/api/posts", json={"title": "Hello World"}).status_code == 409

    post["meta"]["title"] = 'Tricky: "quotes" --- & dashes'
    post["body"] = "First\nsecond line\n\n---\n\n**bold**"
    saved = client.put("/edit/api/posts/hello-world", json=post)
    page = client.get("/blog/hello-world/").text
    assert "Tricky: &#34;quotes&#34; --- &amp; dashes</h1>" in page
    assert "<strong>bold</strong>" in page
    assert re.search(r"First<br ?/?>\s*second line</p>", page)
    assert "hello-world.md" in client.get("/").text  # listed in the explorer

    url = "/edit/api/posts/hello-world"
    assert client.delete(url, params={"version": saved.json()["version"]}).status_code == 200
    assert client.get("/blog/hello-world/").status_code == 404


def test_does_not_overwrite_outside_changes(client, data_dir):
    item = client.get("/edit/api/content").json()["data"]["projects"]
    (data_dir / "projects.json").write_text("[]")
    assert client.put("/edit/api/data/projects", json=item).status_code == 409
    assert json.loads((data_dir / "projects.json").read_text()) == []


def test_refuses_unsafe_requests(client):
    post = {"title": "Nope"}
    evil = {"Origin": "https://evil.example"}
    assert client.post("/edit/api/posts", json=post, headers=evil).status_code == 403
    assert client.get("/edit/api/content", headers={"Host": "evil.example"}).status_code == 400
    update = {"meta": {}, "body": "", "version": ""}
    assert client.put("/edit/api/posts/..%5Cprofile", json=update).status_code == 400
    assert client.put("/edit/api/data/secrets", json={"data": {}, "version": ""}).status_code == 422
