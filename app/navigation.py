"""The site's top-level pages, as shown in the tabline, explorer and welcome dashboard."""

from typing import NamedTuple


class NavPage(NamedTuple):
    name: str  # matches the `active_page` a route renders with
    path: str
    filename: str
    icon: str
    color: str
    search_terms: str  # what the explorer filter matches against
    label: str
    shortcut: str  # key that opens it from the dashboard


NAV_PAGES = [
    NavPage(
        name="overview",
        path="/overview/",
        filename="overview.py",
        icon="fa-brands fa-python",
        color="text-yellow",
        search_terms="overview.py overview home index",
        label="Overview",
        shortcut="o",
    ),
    NavPage(
        name="projects",
        path="/projects/",
        filename="projects.json",
        icon="fa-solid fa-file-code",
        color="text-orange",
        search_terms="projects.json projects",
        label="Projects",
        shortcut="p",
    ),
    NavPage(
        name="blog",
        path="/blog/",
        filename="blog.md",
        icon="fa-brands fa-markdown",
        color="text-purple",
        search_terms="blog.md blog posts articles",
        label="Writing",
        shortcut="b",
    ),
    NavPage(
        name="experience",
        path="/experience/",
        filename="experience.json",
        icon="fa-solid fa-briefcase",
        color="text-blue",
        search_terms="experience.json timeline career skills",
        label="Experience",
        shortcut="e",
    ),
    NavPage(
        name="contact",
        path="/contact/",
        filename="contact.sh",
        icon="fa-solid fa-terminal",
        color="text-green",
        search_terms="contact.sh contact email form",
        label="Contact",
        shortcut="c",
    ),
]
