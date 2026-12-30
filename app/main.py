from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app import __version__, utils
from app.config import SITE_DESCRIPTION, STATIC_DIR, TEMPLATES_DIR
from app.hardcover import fetch_hardcover_stats
from app.navigation import NAV_PAGES

app = FastAPI(
    title="Jacob Inwald Personal Website",
    description="Python Web Application powering jacobinwald.github.io",
    version=__version__,
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

templates = Jinja2Templates(directory=TEMPLATES_DIR)
templates.env.globals["nav_pages"] = NAV_PAGES


class ContactRequest(BaseModel):
    name: str
    email: str
    subject: str
    message: str


def render_page(
    request: Request,
    template: str,
    *,
    title: str,
    description: str = "",
    active_page: str = "",
    status_code: int = 200,
    **context: Any,
) -> HTMLResponse:
    """Render a template with the context every page shares."""
    return templates.TemplateResponse(
        request=request,
        name=template,
        context={
            "title": title,
            "description": description,
            "active_page": active_page,
            "profile": utils.load_profile(),
            "articles": utils.load_posts(),  # listed in the explorer
            **context,
        },
        status_code=status_code,
    )


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return render_page(
        request,
        "index.html",
        title="Jacob Inwald | Software Engineer",
        description=SITE_DESCRIPTION,
        active_page="dashboard",
    )


@app.get("/overview", response_class=HTMLResponse)
@app.get("/overview/", response_class=HTMLResponse)
async def overview_page(request: Request):
    return render_page(
        request,
        "overview.html",
        title="Overview | Jacob Inwald",
        description=SITE_DESCRIPTION,
        active_page="overview",
        projects=[p for p in utils.load_projects() if p.get("featured")][:3],
        posts=utils.load_posts()[:2],
    )


@app.get("/projects", response_class=HTMLResponse)
@app.get("/projects/", response_class=HTMLResponse)
async def projects_page(request: Request):
    return render_page(
        request,
        "projects.html",
        title="Projects Showcase | Jacob Inwald",
        description=(
            "Explore software engineering projects, web applications, "
            "and backend systems by Jacob Inwald."
        ),
        active_page="projects",
        projects=utils.load_projects(),
    )


@app.get("/blog", response_class=HTMLResponse)
@app.get("/blog/", response_class=HTMLResponse)
async def blog_page(request: Request):
    return render_page(
        request,
        "blog.html",
        title="Articles & Engineering Insights | Jacob Inwald",
        description=(
            "Technical writeups, Python guides, and software "
            "engineering architecture posts by Jacob Inwald."
        ),
        active_page="blog",
        posts=utils.load_posts(),
    )


@app.get("/blog/{slug}", response_class=HTMLResponse)
@app.get("/blog/{slug}/", response_class=HTMLResponse)
async def post_detail(request: Request, slug: str):
    post = utils.load_post_by_slug(slug)
    if not post:
        raise HTTPException(status_code=404, detail="Article not found")

    return render_page(
        request,
        "post.html",
        title=f"{post['title']} | Jacob Inwald",
        description=post["summary"],
        active_page="blog",
        post=post,
        hardcover_stats=fetch_hardcover_stats() if slug == "hardcover-reading-stats" else None,
    )


@app.get("/experience", response_class=HTMLResponse)
@app.get("/experience/", response_class=HTMLResponse)
async def experience_page(request: Request):
    return render_page(
        request,
        "experience.html",
        title="Career & Experience | Jacob Inwald",
        description=(
            "Professional background, skills, software engineering "
            "experience, and timeline of Jacob Inwald."
        ),
        active_page="experience",
        experience=utils.load_experience(),
    )


@app.get("/contact", response_class=HTMLResponse)
@app.get("/contact/", response_class=HTMLResponse)
async def contact_page(request: Request):
    return render_page(
        request,
        "contact.html",
        title="Contact | Jacob Inwald",
        description=(
            "Get in touch with Jacob Inwald for engineering opportunities, "
            "collaborations, or inquiries."
        ),
        active_page="contact",
    )


# API & Metadata Routes
@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "app": "jacobinwald-site",
        "version": __version__,
        "python": "3.11+",
    }


@app.get("/api/projects")
async def api_projects():
    return utils.load_projects()


@app.get("/api/posts")
async def api_posts():
    return utils.load_posts()


@app.post("/api/contact")
async def api_contact(payload: ContactRequest):
    return {
        "success": True,
        "message": f"Thank you {payload.name}, your message has been received!",
    }


@app.get("/sitemap.xml")
async def sitemap():
    return Response(content=utils.generate_sitemap_xml(), media_type="application/xml")


@app.get("/rss.xml")
async def rss_feed():
    return Response(content=utils.generate_rss_xml(), media_type="application/xml")


@app.exception_handler(404)
async def custom_404_handler(request: Request, exc: HTTPException):
    return render_page(request, "404.html", title="Page Not Found | Jacob Inwald", status_code=404)
