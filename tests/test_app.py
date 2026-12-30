from fastapi.testclient import TestClient

from app.main import app
from app.navigation import NAV_PAGES

client = TestClient(app)


def test_home_page():
    response = client.get("/")
    assert response.status_code == 200
    assert 'aria-label="Jacob"' in response.text
    for page in NAV_PAGES:
        assert f'href="{page.path}" class="row-link"' in response.text


def test_overview_page():
    response = client.get("/overview")
    assert response.status_code == 200
    assert "University of Edinburgh" in response.text


def test_projects_page():
    response = client.get("/projects")
    assert response.status_code == 200
    assert "CRATE" in response.text


def test_blog_page():
    response = client.get("/blog")
    assert response.status_code == 200
    assert "Web Garden" in response.text
    assert "Hardcover Reading Tracker" in response.text


def test_post_detail_page():
    response = client.get("/blog/website-garden")
    assert response.status_code == 200
    assert "Web Garden" in response.text

    response2 = client.get("/blog/hardcover-reading-stats")
    assert response2.status_code == 200
    assert "Hardcover" in response2.text


def test_experience_page():
    response = client.get("/experience")
    assert response.status_code == 200
    assert "PostgreSQL" in response.text
    assert "Darktrace" in response.text


def test_contact_page():
    response = client.get("/contact")
    assert response.status_code == 200
    assert 'id="contact-form"' in response.text


def test_api_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app"] == "jacobinwald-site"


def test_api_contact():
    payload = {
        "name": "Alex",
        "email": "alex@example.com",
        "subject": "Inquiry",
        "message": "Hello Jacob!",
    }
    response = client.post("/api/contact", json=payload)
    assert response.status_code == 200
    assert response.json()["success"] is True


def test_sitemap_xml():
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert "urlset" in response.text


def test_rss_xml():
    response = client.get("/rss.xml")
    assert response.status_code == 200
    assert "<rss" in response.text


def test_404_handler():
    response = client.get("/some-non-existent-route")
    assert response.status_code == 404
    assert "404" in response.text
