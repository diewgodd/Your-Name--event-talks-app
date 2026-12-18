"""Fetch, parse, split, and sanitize BigQuery Atom release notes."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape, unescape
from html.parser import HTMLParser
import re
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

FEED_URL = "https://docs.cloud.google.com/feeds/bigquery-release-notes.xml"
DOCS_BASE_URL = "https://docs.cloud.google.com"
ATOM_NS = "{http://www.w3.org/2005/Atom}"

_H3_PATTERN = re.compile(r"<h3>(.*?)</h3>", re.IGNORECASE | re.DOTALL)
_ALLOWED_TAGS = {"a", "b", "br", "code", "em", "i", "li", "ol", "p", "pre", "strong", "ul"}
_VOID_TAGS = {"br"}
_IGNORED_CONTENT_TAGS = {"script", "style"}


class _HTMLSanitizer(HTMLParser):
    """Whitelist-based HTML sanitizer for release note snippets."""

    def __init__(self, base_url: str = DOCS_BASE_URL) -> None:
        super().__init__(convert_charrefs=False)
        self.base_url = base_url
        self._parts: list[str] = []
        self._skip_depth = 0
        self._open_tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in _IGNORED_CONTENT_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0 or tag not in _ALLOWED_TAGS:
            return

        if tag == "a":
            href = self._safe_href(dict(attrs).get("href"))
            if href:
                self._parts.append(
                    f'<a href="{escape(href, quote=True)}" '
                    'target="_blank" rel="noopener noreferrer">'
                )
            else:
                self._parts.append("<a>")
        else:
            self._parts.append(f"<{tag}>")

        if tag not in _VOID_TAGS:
            self._open_tags.append(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _IGNORED_CONTENT_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0 or tag not in _ALLOWED_TAGS or tag in _VOID_TAGS:
            return
        if tag in self._open_tags:
            while self._open_tags:
                top = self._open_tags.pop()
                self._parts.append(f"</{top}>")
                if top == tag:
                    break

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(escape(data))

    def handle_entityref(self, name: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(f"&#{name};")

    def _safe_href(self, raw_href: str | None) -> str | None:
        if not raw_href:
            return None
        resolved = urljoin(self.base_url, raw_href.strip())
        parsed = urlparse(resolved)
        if parsed.scheme in {"http", "https"}:
            return resolved
        return None

    def get_html(self) -> str:
        while self._open_tags:
            self._parts.append(f"</{self._open_tags.pop()}>")
        return "".join(self._parts).strip()


class _HTMLTextExtractor(HTMLParser):
    """Extract clean single-line text from an HTML snippet."""

    _BLOCK_TAGS = {"p", "li", "br", "ul", "ol", "pre"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self._BLOCK_TAGS:
            self._chunks.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._BLOCK_TAGS:
            self._chunks.append(" ")

    def handle_data(self, data: str) -> None:
        self._chunks.append(data)

    def get_text(self) -> str:
        raw = "".join(self._chunks)
        return re.sub(r"\s+", " ", raw).strip()


def sanitize_html(raw_html: str) -> str:
    """Sanitize release note HTML to safe markup with external links."""
    sanitizer = _HTMLSanitizer()
    sanitizer.feed(raw_html)
    sanitizer.close()
    return sanitizer.get_html()


def html_to_text(raw_html: str) -> str:
    """Convert release note HTML to normalized plain text."""
    extractor = _HTMLTextExtractor()
    extractor.feed(raw_html)
    extractor.close()
    return extractor.get_text()


def _strip_tags(raw_html: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", raw_html)).strip()


def split_entry_updates(
    entry_id: str,
    date_title: str,
    updated: str,
    link: str,
    content_html: str,
) -> list[dict[str, Any]]:
    """Split a date entry's HTML body into individual categorized updates."""
    matches = list(_H3_PATTERN.finditer(content_html or ""))
    sections: list[tuple[str, str]] = []

    if not matches:
        body = (content_html or "").strip()
        if body:
            sections.append(("Update", body))
    else:
        preamble = content_html[: matches[0].start()].strip()
        if preamble:
            sections.append(("Update", preamble))

        for idx, match in enumerate(matches):
            category = _strip_tags(match.group(1)) or "Update"
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(content_html)
            body = content_html[start:end].strip()
            if body:
                sections.append((category, body))

    updates: list[dict[str, Any]] = []
    for idx, (category, raw_body) in enumerate(sections, start=1):
        clean_html = sanitize_html(raw_body)
        plain_text = html_to_text(clean_html)
        if not plain_text:
            continue
        updates.append(
            {
                "id": f"{entry_id}#{idx}",
                "date": date_title,
                "updated": updated,
                "link": link,
                "category": category,
                "html": clean_html,
                "text": plain_text,
            }
        )
    return updates


def parse_atom_feed(xml_text: str) -> dict[str, Any]:
    """Parse BigQuery Atom release notes XML into structured date entries."""
    root = ET.fromstring(xml_text)

    feed_title = (root.findtext(f"{ATOM_NS}title") or "BigQuery - Release notes").strip()
    feed_updated = (root.findtext(f"{ATOM_NS}updated") or "").strip()

    entries: list[dict[str, Any]] = []
    categories_seen: list[str] = []
    total_updates = 0

    for entry_el in root.findall(f"{ATOM_NS}entry"):
        entry_id = (entry_el.findtext(f"{ATOM_NS}id") or "").strip()
        date_title = (entry_el.findtext(f"{ATOM_NS}title") or "Unknown Date").strip()
        updated = (entry_el.findtext(f"{ATOM_NS}updated") or "").strip()

        link = ""
        for link_el in entry_el.findall(f"{ATOM_NS}link"):
            rel = link_el.attrib.get("rel", "alternate")
            if rel == "alternate" and link_el.attrib.get("href"):
                link = link_el.attrib["href"].strip()
                break
        if not link:
            link = f"https://docs.cloud.google.com/bigquery/docs/release-notes"

        content_html = entry_el.findtext(f"{ATOM_NS}content") or ""
        updates = split_entry_updates(
            entry_id=entry_id or date_title,
            date_title=date_title,
            updated=updated,
            link=link,
            content_html=content_html,
        )

        if not updates:
            continue

        for item in updates:
            cat = item["category"]
            if cat not in categories_seen:
                categories_seen.append(cat)

        total_updates += len(updates)
        entries.append(
            {
                "id": entry_id or date_title,
                "date": date_title,
                "updated": updated,
                "link": link,
                "updates": updates,
            }
        )

    return {
        "feed_title": feed_title,
        "feed_updated": feed_updated,
        "feed_url": FEED_URL,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total_entries": len(entries),
        "total_updates": total_updates,
        "categories": categories_seen,
        "entries": entries,
    }


def fetch_release_notes(feed_url: str = FEED_URL, timeout: int = 15) -> dict[str, Any]:
    """Fetch and parse the live BigQuery release notes Atom feed."""
    req = Request(
        feed_url,
        headers={
            "User-Agent": "BigQueryReleaseNotesApp/1.0",
            "Accept": "application/atom+xml, application/xml, text/xml;q=0.9",
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        raw_bytes = resp.read()
    xml_text = raw_bytes.decode("utf-8", errors="replace")
    return parse_atom_feed(xml_text)
