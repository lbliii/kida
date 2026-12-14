"""Verify Furatena's Pages artifact and keep old bookmarks usable."""

import json
import os
import shutil
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import format_datetime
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
    # Furatena 0.3 freezes only the standard icon and manifest filenames.
    artwork = Path("branding/landscape.svg")
    shutil.copyfile(site / "theme/assets" / artwork, public / "docs-theme" / artwork)
    image = site / "assets/images/kida-jungle-components-hero.webp"
    (public / "assets/images").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(image, public / "assets/images" / image.name)
    # Only remove Furatena's dynamic preview URLs from the static copy.
    image_meta = f'<meta id="fura-doc-og-image" property="og:image" content="{origin}og/'
    feed = f'<link rel="alternate" type="application/rss+xml" href="{prefix}rss.xml">'
    for page in public.rglob("*.html"):
        head, end, body = page.read_text().partition("</head>")
        if not end:
            continue
        if not (public / "og").is_dir():
            head = "".join(
                line
                for line in head.splitlines(keepends=True)
                if not line.lstrip().startswith(image_meta)
            )
        page.write_text(head + feed + end + body)
    # Keep previously installed web apps on the old manifest URL.
    branding = "docs-theme/branding/"
    manifest = json.loads((public / branding / "site.webmanifest").read_text())
    manifest["start_url"] = prefix
    for icon in manifest["icons"]:
        icon["src"] = prefix + branding + icon["src"]
    (public / "site.webmanifest").write_text(json.dumps(manifest, indent=2) + "\n")
    publish_releases()
    root = site.parent.as_posix() + "/"
    for metadata in public.rglob("*.json"):
        text = metadata.read_text()
        if root in text:
            portable = text.replace(root, "")
            json.loads(portable)
            metadata.write_text(portable)


def publish_releases() -> None:
    """Retain subscribers, release dates and stable item IDs during the migration."""
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Kida"
    ET.SubElement(channel, "link").text = origin
    ET.SubElement(channel, "description").text = "Kida release notes"
    releases = []
    for source in (site / "content/releases").glob("[0-9]*.md"):
        meta = yaml.safe_load(source.read_text().split("---", 2)[1])
        if meta.get("draft"):
            continue
        releases.append((meta["date"], source.stem, meta))

    for day, version, meta in sorted(releases, reverse=True):
        route = f"releases/{version}/"
        page = public / route / "index.html"
        html = page.read_text()
        marker = 'id="fura-doc-jsonld" type="application/ld+json">{'
        if html.count(marker) != 1:
            raise ValueError(f"Review Furatena release metadata for {route}")
        html = html.replace(marker, marker + f'"datePublished": "{day.isoformat()}",')
        page.write_text(html)

        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = str(meta["title"])
        ET.SubElement(item, "link").text = origin + route
        ET.SubElement(item, "guid", isPermaLink="false").text = prefix + route
        ET.SubElement(item, "description").text = meta["description"]
        midnight = datetime.combine(day, datetime.min.time(), tzinfo=UTC)
        ET.SubElement(item, "pubDate").text = format_datetime(midnight)
    ET.ElementTree(rss).write(public / "rss.xml", encoding="utf-8", xml_declaration=True)


def verify_product_pages() -> None:
    """Check the frozen view, cross-links and searchable Markdown for product pages."""
    home = (public / "index.html").read_text()
    if 'class="panorama"' not in home or 'name="comparison"' not in home:
        raise ValueError("The home view did not render the product example")
    if not (public / "docs-theme/branding/landscape.svg").stat().st_size:
        raise ValueError("Missing homepage artwork")
    entries = json.loads((public / "search.json").read_text())["entries"]
    indexed = {urlsplit(entry["url"]).path for entry in entries}
    for section in ("product", "use-cases"):
        overview = (public / section / "index.html").read_text()
        for source in (site / "content" / section).glob("*.md"):
            slug = section if source.stem == "_index" else f"{section}/{source.stem}"
            path = f"{prefix}{slug}/"
            html = (public / slug / "index.html").read_text()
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

    def require_link(source: str, target: str) -> None:
        path = f"{prefix}{target}/"
        if path not in indexed:
            raise ValueError(f"Missing from search: {path}. Check type: doc in front matter.")
        if f'href="{path}"' not in (public / source / "index.html").read_text():
            raise ValueError(f"Missing link from {source} to {path}")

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
