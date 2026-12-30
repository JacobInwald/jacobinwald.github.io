#!/usr/bin/env python3
"""
Static Site Generator (SSG) Build Script.
Renders FastAPI routes to static HTML/XML files in `dist/` for GitHub Pages publishing.
"""

import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import DIST_DIR, STATIC_DIR
from app.main import app
from app.utils import load_posts


def build_site(dist_dir: Path = DIST_DIR) -> None:
    print("🚀 Starting build process...")

    # 1. Clean and recreate dist/ directory
    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)

    client = TestClient(app)

    # 2. Define routes to render
    routes = [
        ("/", dist_dir / "index.html"),
        ("/overview", dist_dir / "overview" / "index.html"),
        ("/projects", dist_dir / "projects" / "index.html"),
        ("/blog", dist_dir / "blog" / "index.html"),
        ("/experience", dist_dir / "experience" / "index.html"),
        ("/contact", dist_dir / "contact" / "index.html"),
        ("/sitemap.xml", dist_dir / "sitemap.xml"),
        ("/rss.xml", dist_dir / "rss.xml"),
    ]

    # Add dynamic blog post routes
    posts = load_posts()
    for post in posts:
        slug = post["slug"]
        routes.append((f"/blog/{slug}", dist_dir / "blog" / slug / "index.html"))

    # Render 404 page
    res = client.get("/non-existent-page")
    out_404 = dist_dir / "404.html"
    out_404.write_bytes(res.content)
    print("  [200] /404 -> 404.html")

    # 3. Render all routes
    for route, dest_path in routes:
        response = client.get(route)
        if response.status_code != 200:
            print(f"❌ Failed to render route {route}: Status {response.status_code}")
            sys.exit(1)

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(response.content)
        print(f"  [{response.status_code}] {route} -> {dest_path.relative_to(dist_dir)}")

    # 4. Copy static assets to dist/static
    dist_static = dist_dir / "static"
    if STATIC_DIR.exists():
        shutil.copytree(STATIC_DIR, dist_static)
        print(f"  [assets] Copied {STATIC_DIR} -> {dist_static}")

    # 5. Create .nojekyll for GitHub Pages
    nojekyll = dist_dir / ".nojekyll"
    nojekyll.touch()
    print("  [config] Created .nojekyll file for GitHub Pages")

    print(f"\n✅ Build completed successfully! Static output available in `{dist_dir}`.")


if __name__ == "__main__":
    build_site()
