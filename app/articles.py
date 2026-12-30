"""Turns an article's Markdown into HTML, with photos as captioned figures."""

import re
import xml.etree.ElementTree as ET
from typing import Any

import markdown
from markdown.extensions import Extension
from markdown.extensions.toc import TocExtension, slugify
from markdown.treeprocessors import Treeprocessor
from PIL import Image

from app.config import STATIC_DIR


def render_article(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Return the article's HTML and its top-level headings."""
    converter = markdown.Markdown(
        extensions=[
            "fenced_code",
            "tables",
            "codehilite",
            "nl2br",
            # Prefixed so a heading can't share an id with part of the page
            TocExtension(slugify=lambda value, sep: f"section-{slugify(value, sep)}"),
            PhotoExtension(),
        ]
    )
    html = converter.convert(text)
    return html, converter.toc_tokens  # type: ignore[attr-defined]


class PhotoExtension(Extension):
    def extendMarkdown(self, md: markdown.Markdown) -> None:  # noqa: N802
        # After inline Markdown (priority 20) has produced the <img> elements
        md.treeprocessors.register(PhotoProcessor(md), "photos", 15)


class PhotoProcessor(Treeprocessor):
    """Turn paragraphs that hold only images into figures, side by side if several."""

    def run(self, root: ET.Element) -> None:
        for block in root.iter("p"):
            images = block.findall("img")
            text = (block.text or "") + "".join(child.tail or "" for child in block)
            only_images = all(child.tag in ("img", "br") for child in block)
            if not images or not only_images or text.strip():
                continue

            block.clear()
            block.tag = "div"
            block.set("class", "photos")
            for image in images:
                block.append(make_figure(image))


def make_figure(image: ET.Element) -> ET.Element:
    figure = ET.Element("figure")
    image.tail = None
    image.set("loading", "lazy")
    size = photo_size(image.get("src", ""))
    if size:
        # Lets the browser reserve the space, so text doesn't jump as photos load
        image.set("width", str(size[0]))
        image.set("height", str(size[1]))
        figure.set("style", f"--ratio: {size[0] / size[1]:.4f}")
    figure.append(image)
    if image.get("alt"):
        ET.SubElement(figure, "figcaption").text = image.get("alt")
    return figure


def photo_size(url: str) -> tuple[int, int] | None:
    match = re.fullmatch(r"/static/(images/[\w./-]+)", url)
    if not match or ".." in url:
        return None
    try:
        with Image.open(STATIC_DIR / match[1]) as photo:
            return photo.size
    except OSError:
        return None
