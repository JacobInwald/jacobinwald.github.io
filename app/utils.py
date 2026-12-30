import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any

import markdown
import yaml

from app.config import (
    DATA_DIR,
    POSTS_DIR,
    SITE_DESCRIPTION,
    SITE_TITLE,
    SITE_URL,
)


def load_json(file_path: Path) -> Any:
    if not file_path.exists():
        return None
    with open(file_path, encoding="utf-8") as f:
        return json.load(f)


def load_profile() -> dict[str, Any]:
    data = load_json(DATA_DIR / "profile.json")
    return data if isinstance(data, dict) else {}


def load_projects() -> list[dict[str, Any]]:
    data = load_json(DATA_DIR / "projects.json")
    return data if isinstance(data, list) else []


def load_experience() -> list[dict[str, Any]]:
    data = load_json(DATA_DIR / "experience.json")
    return data if isinstance(data, list) else []


def split_frontmatter(content: str) -> tuple[dict[str, Any], str]:
    """Split a post into its YAML metadata and Markdown body."""
    match = re.match(r"---\n(.*?\n)---(?:\n|$)(.*)", content, re.DOTALL)
    if not match:
        return {}, content
    return yaml.safe_load(match[1]) or {}, match[2].strip("\n")


def parse_post_file(post_path: Path) -> dict[str, Any] | None:
    if not post_path.exists():
        return None

    slug = post_path.stem
    metadata, raw_markdown = split_frontmatter(post_path.read_text(encoding="utf-8"))

    html_content = markdown.markdown(
        raw_markdown,
        extensions=["fenced_code", "tables", "toc", "codehilite", "nl2br"],
    )

    date_val = metadata.get("date", "")
    date_str = date_val.strftime("%Y-%m-%d") if isinstance(date_val, datetime) else str(date_val)

    return {
        "slug": slug,
        "title": metadata.get("title", slug.replace("-", " ").title()),
        "date": date_str,
        "summary": metadata.get("summary", ""),
        "tags": metadata.get("tags", []),
        "links": metadata.get("links") or [],
        "read_time": metadata.get("read_time", "3 min read"),
        "content_html": html_content,
        "raw_markdown": raw_markdown,
    }


def load_posts() -> list[dict[str, Any]]:
    if not POSTS_DIR.exists():
        return []

    posts = []
    for file_path in POSTS_DIR.glob("*.md"):
        post = parse_post_file(file_path)
        if post:
            posts.append(post)

    # Newest first; posts from the same day in title order
    posts.sort(key=lambda post: post["title"])
    posts.sort(key=lambda post: post["date"], reverse=True)
    return posts


def load_post_by_slug(slug: str) -> dict[str, Any] | None:
    post_path = POSTS_DIR / f"{slug}.md"
    return parse_post_file(post_path)


def _absolute_url(path: str) -> str:
    return f"{SITE_URL.rstrip('/')}{path}"


def _add_text_elements(parent: ET.Element, **fields: str) -> None:
    for tag, text in fields.items():
        ET.SubElement(parent, tag).text = text


def _to_xml_document(root: ET.Element) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def generate_sitemap_xml() -> str:
    urlset = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")

    for route in ["/", "/overview", "/projects", "/blog", "/experience", "/contact"]:
        _add_text_elements(
            ET.SubElement(urlset, "url"),
            loc=_absolute_url(route),
            changefreq="weekly",
            priority="1.0" if route == "/" else "0.8",
        )

    for post in load_posts():
        _add_text_elements(
            ET.SubElement(urlset, "url"),
            loc=_absolute_url(f"/blog/{post['slug']}"),
            changefreq="monthly",
            priority="0.7",
        )

    return _to_xml_document(urlset)


def generate_rss_xml() -> str:
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    _add_text_elements(channel, title=SITE_TITLE, link=SITE_URL, description=SITE_DESCRIPTION)

    for post in load_posts():
        post_url = _absolute_url(f"/blog/{post['slug']}")
        _add_text_elements(
            ET.SubElement(channel, "item"),
            title=post["title"],
            link=post_url,
            description=post["summary"],
            guid=post_url,
        )

    return _to_xml_document(rss)
