from build import build_site


def test_build_script(tmp_path):
    dist_dir = tmp_path / "dist"
    build_site(dist_dir)
    assert (dist_dir / "index.html").exists()
    assert (dist_dir / "projects" / "index.html").exists()
    assert (dist_dir / "blog" / "index.html").exists()
    assert (dist_dir / "experience" / "index.html").exists()
    assert (dist_dir / "contact" / "index.html").exists()
    assert (dist_dir / "404.html").exists()
    assert (dist_dir / "sitemap.xml").exists()
    assert (dist_dir / "rss.xml").exists()
    assert (dist_dir / ".nojekyll").exists()
    assert (dist_dir / "static" / "css" / "main.css").exists()
