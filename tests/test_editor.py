import json
import re
import shutil
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import articles, utils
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
    monkeypatch.setattr(articles, "STATIC_DIR", tmp_path / "static")
    monkeypatch.setattr(server, "PHOTOS_DIR", tmp_path / "static" / "images" / "posts")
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


def phone_photo(image_format):
    """A portrait photo with a GPS location, as a phone would save it."""
    exif = Image.Exif()
    exif.get_ifd(0x8825)[1] = "N"
    size = (1500, 3000)
    if image_format == "JPEG":
        # Stored sideways, with a tag saying to turn it (HEIF files are already upright)
        exif[0x0112] = 6
        size = (3000, 1500)
    output = BytesIO()
    Image.new("RGB", size, "orange").save(output, image_format, exif=exif)
    return output.getvalue()


@pytest.mark.parametrize("image_format", ["JPEG", "HEIF"])
def test_photo_is_prepared_and_shown(client, tmp_path, image_format):
    url = "/edit/api/posts/website-garden"
    photo = {"content": phone_photo(image_format), "params": {"name": "My Photo.jpg"}}
    first, second = (client.post(f"{url}/photos", **photo).json()["url"] for _ in range(2))
    assert first == "/static/images/posts/website-garden/my-photo.webp"
    assert second == "/static/images/posts/website-garden/my-photo-2.webp"

    with Image.open(tmp_path / first.lstrip("/")) as saved:
        assert saved.size == (1000, 2000)  # upright and smaller
        assert not saved.getexif()

    posts = client.get("/edit/api/content").json()["posts"]
    post = next(post for post in posts if post["slug"] == "website-garden")
    post["body"] = f"## One\n\n![A *view*]({first})\n![]({second})\n\n## Two"
    assert client.put(url, json=post).status_code == 200
    page = client.get("/blog/website-garden/").text
    assert page.count("<figure") == 2
    assert page.count("<figcaption>") == 1
    assert 'height="2000"' in page
    assert 'href="#section-two"' in page


def test_refuses_files_that_are_not_photos(client, tmp_path):
    url = "/edit/api/posts/website-garden/photos"
    assert client.post(url, params={"name": "x.png"}, content=b"nope").status_code == 400
    missing = "/edit/api/posts/missing/photos"
    assert client.post(missing, params={"name": "x"}, content=b"").status_code == 404
    assert not (tmp_path / "static").exists()
