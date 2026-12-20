"""Verify Furatena's Pages artifact and keep old bookmarks usable."""

import json
import os
import shutil
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import yaml

site = Path(__file__).resolve().parent
output = Path(os.environ.get("FURA_OUTPUT_ROOT", site)).resolve()
public = output / "pages"
prefix = "/kida/"
origin = "https://lbliii.github.io" + prefix


def stage() -> None:
    """Package only browser assets and portable metadata for GitHub Pages."""
    # Keep the original export (including its build manifest) intact for inspection.
    shutil.copytree(
        output / "public",
        public,
        ignore=shutil.ignore_patterns(
            "__pycache__", "*.py", "*.pyc", "AGENTS.md", "export.manifest.json"
        ),
    )
    image = site / "assets/images/kida-jungle-components-hero.webp"
    (public / "assets/images").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(image, public / "assets/images" / image.name)
    # Keep previously installed web apps on the old manifest URL.
    branding = "docs-theme/branding/"
    manifest = json.loads((public / branding / "site.webmanifest").read_text())
    manifest["start_url"] = prefix
    for icon in manifest["icons"]:
        icon["src"] = prefix + branding + icon["src"]
    (public / "site.webmanifest").write_text(json.dumps(manifest, indent=2) + "\n")
    root = site.parent.as_posix() + "/"
    for metadata in public.rglob("*.json"):
        text = metadata.read_text()
        if root in text:
            portable = text.replace(root, "")
            json.loads(portable)
            metadata.write_text(portable)


def verify_feed(pages: list[dict]) -> None:
    """Check the native feed against published releases before upload."""
    feed = f'<link rel="alternate" type="application/rss+xml" href="{prefix}rss.xml">'
    if (public / "index.html").read_text().count(feed) != 1:
        raise ValueError("Expected one release feed link on the homepage")
    releases = {page["url"] for page in pages if page["slug"].startswith("releases/")}
    items = ET.parse(public / "rss.xml").findall("channel/item")
    if not items or len(items) != len(releases):
        raise ValueError("The release feed and public catalog differ")
    for item in items:
        path = item.findtext("guid") or ""
        if path not in releases or item.findtext("link") != origin + path.removeprefix(prefix):
            raise ValueError(f"Unexpected release link or item ID {path}")
        releases.remove(path)
        html = (public / path.removeprefix(prefix) / "index.html").read_text()
        date = parsedate_to_datetime(item.findtext("pubDate") or "").date().isoformat()
        marker = 'id="fura-doc-jsonld" type="application/ld+json">'
        block = html.partition(marker)[2].partition("</script>")[0]
        if block.count('"datePublished"') != 1 or json.loads(block)["datePublished"] != date:
            raise ValueError(f"Check publication date for {path}")


def verify_product_pages() -> None:
    """Check the frozen view, cross-links and searchable Markdown for product pages."""
    home = (public / "index.html").read_text()
    required = (
        'class="assembly"',
        'class="nav-search-trigger"',
        "data-fura-theme-switch",
        'name="assemble"',
        'name="validation"',
        "K-CMP-001",
        "lable",
    )
    for marker in required:
        if marker not in home:
            raise ValueError(f"Missing assembly homepage element {marker}")
    # Use the publisher's actual mount. A loose file outside the pack is insufficient.
    pack = "docs-presentation/assembly/"
    stylesheet = f"{prefix}{pack}styles/product.css"
    if "↗" in home:
        raise ValueError("Remove redundant link arrows from the homepage")
    missing = (public / "404.html").read_text()
    for marker in (
        stylesheet,
        'class="assembly inner site-chrome"',
        'name="robots" content="noindex',
        'id="error-headline"',
        f'href="{prefix}"',
        f'href="{prefix}search/"',
    ):
        if marker not in missing:
            raise ValueError(f"Missing 404 page element {marker}")
    if "/errors/suggest" in missing:
        raise ValueError("Static 404 page requires a live suggestion endpoint")
    # A valid marketing page alone does not guarantee a themed reader.
    for section in ("docs", "api"):
        reader = (public / section / "index.html").read_text()
        if section == "docs":
            start = (public / "docs/get-started/index.html").read_text()
            sidebar = start.partition('data-fura-nav-src="')[2].partition('"')[0]
            if not sidebar or f'data-fura-nav-src="{sidebar}"' not in reader:
                raise ValueError("The documentation overview must open the Get Started sidebar")
        if any(
            marker in reader
            for marker in (
                'name="furatena:presentation-skin"',
                "data-fura-theme-use=",
                "/docs-theme/local/skin/",
            )
        ):
            raise ValueError(f"Unexpected skin in {section}. Use the Docs layout directly.")
        for marker in (
            stylesheet,
            'class="assembly inner site-chrome"',
            'class="pathways"',
            f'href="{prefix}docs/"',
            f'href="{prefix}api/"',
            "data-reader-guide",
            "data-reader-bar",
            "data-fura-theme-switch",
            f"{prefix}docs-theme/local/js/docs-enhance.js",
            f"{prefix}docs-theme/local/js/fura-theme.js",
            "data-reader-focus",
            'id="reader-formats"',
            'id="reader-links"',
            'id="reader-agent"',
        ):
            if marker not in reader:
                raise ValueError(f"Missing {section} reader element {marker}")
        if "Set up Furatena" in reader or 'href="/platform/"' in reader:
            raise ValueError(f"Unexpected publisher navigation in {section}")
    for name in ("styles/product.css",):
        asset = public / pack / name
        if f"{prefix}{pack}{name}" not in home or not asset.is_file() or not asset.stat().st_size:
            raise ValueError(f"Missing assembly asset or link for {name}")
    entries = json.loads((public / "search.json").read_text())["entries"]
    indexed = {urlsplit(entry["url"]).path for entry in entries}
    for section in ("product", "use-cases"):
        overview = (public / section / "index.html").read_text()
        for source in (site / "content" / section).glob("*.md"):
            slug = section if source.stem == "_index" else f"{section}/{source.stem}"
            path = f"{prefix}{slug}/"
            html = (public / slug / "index.html").read_text()
            if stylesheet not in html or 'class="assembly inner"' not in html:
                raise ValueError(f"Missing product theme for {path}")
            if 'class="intro"' not in html or not (public / slug / "index.md").stat().st_size:
                raise ValueError(f"Incomplete product view for {path}")
            if path not in indexed or f'href="{path}"' not in home:
                raise ValueError(f"Missing search entry or home link for {path}")
            if slug != section and f'href="{path}"' not in overview:
                raise ValueError(f"Missing overview link for {path}")


def verify() -> None:
    verify_product_pages()
    catalog = json.loads((public / "catalog.json").read_text())
    if not catalog["pages"] or not (public / "search.json").stat().st_size:
        raise ValueError("Empty documentation export")
    verify_feed(catalog["pages"])
    for page in catalog["pages"]:
        url = page["url"]
        if not url.startswith(prefix):
            raise ValueError(f"Unexpected project URL {url}")
        folder = public / url.removeprefix(prefix)
        if not (folder / "index.html").is_file():
            raise ValueError(f"Missing HTML for {url}")
    for route in ("", "docs/", "docs/get-started/"):
        index = public / route / "index.html"
        canonical = f'rel="canonical" href="{origin}{route}"'
        if canonical not in index.read_text() or not (index.parent / "index.md").is_file():
            raise ValueError(f"Check canonical URL and Markdown for {index}")
    for name in ("llms.txt", "sitemap.xml"):
        if not (public / name).stat().st_size:
            raise ValueError(f"Empty {name}")


def verify_discovery() -> None:
    """A catalog page can exist without being reachable in static search."""
    entries = json.loads((public / "search.json").read_text())["entries"]
    indexed = {urlsplit(entry["url"]).path for entry in entries}
    tags = {tag for entry in entries for tag in entry["tags"]}

    def require_link(source: str, target: str, fragment: str = "") -> None:
        path = f"{prefix}{target}/"
        if path not in indexed:
            raise ValueError(f"Missing from search: {path}. Check type: doc in front matter.")
        if f'href="{path}{fragment}"' not in (public / source / "index.html").read_text():
            raise ValueError(f"Missing link from {source} to {path}{fragment}")
        if fragment and f'id="{fragment[1:]}"' not in (public / target / "index.html").read_text():
            raise ValueError(f"Missing anchor at {path}{fragment}")

    require_link("", "docs/get-started")
    require_link("docs", "docs/get-started")
    require_link("docs/get-started", "docs/get-started/quickstart")
    require_link(
        "docs/get-started/quickstart", "docs/usage/components", "#component-source-and-imports"
    )
    for item in ET.parse(public / "rss.xml").findall(".//item/link"):
        require_link("releases", urlsplit(item.text or "").path.removeprefix(prefix).strip("/"))
    tracks = yaml.safe_load((site / "data/tracks.yaml").read_text())
    for slug, track in tracks.items():
        require_link("tracks", f"tracks/{slug}")
        for lesson in track["items"]:
            require_link(f"tracks/{slug}", lesson)
    for rule in (site / "legacy-urls.tsv").read_text().splitlines():
        source, target = rule.split("\t")
        for tag in parse_qs(urlsplit(target).query).get("tag", []):
            if tag not in tags:
                raise ValueError(f"{source} forwards to an empty search for {tag!r}")


def forward(source: str, target: str) -> None:
    # Never overwrite a canonical document or silently redirect to a missing page.
    output = public / source / "index.html"
    destination = public / urlsplit(target).path / "index.html"
    if not output.resolve().is_relative_to(public) or not destination.resolve().is_relative_to(
        public
    ):
        raise ValueError("Expected paths inside the export")
    if not destination.is_file() or output.exists():
        raise ValueError(f"Invalid forwarding rule {source} -> {target}")
    output.parent.mkdir(parents=True, exist_ok=True)
    url = escape(prefix + target)
    output.write_text(
        '<!doctype html><meta charset="utf-8"><title>Documentation moved</title>'
        '<meta name="robots" content="noindex">'
        f'<link rel="canonical" href="{escape(origin + target)}">'
        f'<meta http-equiv="refresh" content="0;url={url}">'
        f'<a href="{url}">Continue to the documentation</a>\n'
    )


if __name__ == "__main__":
    stage()
    verify()
    verify_discovery()
    for rule in (site / "legacy-urls.tsv").read_text().splitlines():
        forward(*rule.split("\t"))
