"""Reads and writes the files in app/data, and serves the real site for previews.

Every save carries the version (a content hash) it was based on, so a file changed
elsewhere, such as in a code editor or by git, is never silently overwritten.
"""

import hashlib
import json
import re
import shutil
from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import DATA_DIR, PHOTOS_DIR, POSTS_DIR
from app.main import app as site
from app.utils import split_frontmatter
from editor.photos import add_photo

DataName = Literal["profile", "projects", "experience"]
MAX_PHOTO_BYTES = 50_000_000

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def reject_other_origins(request: Request, call_next):
    """Stop other websites open in the same browser from writing files."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin != f"http://{request.headers['host']}":
        return JSONResponse({"detail": "Cross-origin request refused"}, status_code=403)
    return await call_next(request)


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


class DataUpdate(BaseModel):
    data: dict[str, Any] | list[dict[str, Any]]
    version: str


class PostUpdate(BaseModel):
    meta: dict[str, Any]
    body: str
    version: str


class NewPost(BaseModel):
    title: str


def version_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_version(path: Path, version: str) -> None:
    if not path.exists() or version_of(path) != version:
        raise HTTPException(409, f"{path.name} was changed outside the editor")


def write(path: Path, content: str) -> str:
    """Replace the file in one step, so a crash can't leave it half-written."""
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)
    return version_of(path)


def post_path(slug: str) -> Path:
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        raise HTTPException(400, "Invalid article name")
    return POSTS_DIR / f"{slug}.md"


def read_post(path: Path) -> dict[str, Any]:
    meta, body = split_frontmatter(path.read_text(encoding="utf-8"))
    meta["date"] = str(meta.get("date", ""))
    return {"slug": path.stem, "meta": meta, "body": body, "version": version_of(path)}


def format_post(meta: dict[str, Any], body: str) -> str:
    frontmatter = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=10_000)
    return f"---\n{frontmatter}---\n\n{body.strip()}\n"


@app.get("/edit/api/content")
def get_content() -> dict[str, Any]:
    paths = {name: DATA_DIR / f"{name}.json" for name in ("profile", "projects", "experience")}
    return {
        "data": {
            name: {"data": json.loads(path.read_text("utf-8")), "version": version_of(path)}
            for name, path in paths.items()
        },
        "posts": [read_post(path) for path in sorted(POSTS_DIR.glob("*.md"))],
    }


@app.put("/edit/api/data/{name}")
def save_data(name: DataName, update: DataUpdate) -> dict[str, str]:
    if isinstance(update.data, dict) != (name == "profile"):
        raise HTTPException(400, f"Wrong kind of data for {name}")
    path = DATA_DIR / f"{name}.json"
    check_version(path, update.version)
    content = json.dumps(update.data, indent=2, ensure_ascii=False) + "\n"
    return {"version": write(path, content)}


@app.post("/edit/api/posts")
def create_post(new: NewPost) -> dict[str, Any]:
    path = post_path(re.sub(r"[^a-z0-9]+", "-", new.title.lower()).strip("-"))
    if path.exists():
        raise HTTPException(409, "There is already an article with that title")
    meta = {"title": new.title.strip(), "date": date.today().isoformat(), "summary": ""}
    write(path, format_post(meta, ""))
    return read_post(path)


@app.put("/edit/api/posts/{slug}")
def save_post(slug: str, update: PostUpdate) -> dict[str, str]:
    path = post_path(slug)
    check_version(path, update.version)
    return {"version": write(path, format_post(update.meta, update.body))}


@app.delete("/edit/api/posts/{slug}")
def delete_post(slug: str, version: str) -> dict[str, bool]:
    path = post_path(slug)
    check_version(path, version)
    path.unlink()
    shutil.rmtree(PHOTOS_DIR / slug, ignore_errors=True)
    return {"deleted": True}


@app.post("/edit/api/posts/{slug}/photos")
async def upload_photo(slug: str, name: str, request: Request) -> dict[str, str]:
    if not post_path(slug).exists():
        raise HTTPException(404, "That article doesn't exist")
    if int(request.headers.get("content-length", MAX_PHOTO_BYTES + 1)) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "That photo is too big (the limit is 50 MB)")
    data = await request.body()
    try:
        photo = await run_in_threadpool(add_photo, data, name, PHOTOS_DIR / slug)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    return {"url": f"/static/images/posts/{slug}/{photo.name}"}


app.mount("/edit", StaticFiles(directory=Path(__file__).parent / "static", html=True))
app.mount("/", site)
