"""Tests for BigQuery release notes parser and Flask API."""

from __future__ import annotations

import unittest
from unittest.mock import patch
from urllib.error import URLError

from app import app
from feed_parser import parse_atom_feed, sanitize_html

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <id>tag:google.com,2016:bigquery-release-notes</id>
  <title>BigQuery - Release notes</title>
  <updated>2026-12-17T00:00:00-08:00</updated>
  <entry>
    <title>December 17, 2026</title>
    <id>tag:google.com,2016:bigquery-release-notes#December_17_2026</id>
    <updated>2026-12-17T00:00:00-08:00</updated>
    <link rel="alternate" href="https://docs.cloud.google.com/bigquery/docs/release-notes#December_17_2026"/>
    <content type="html"><![CDATA[<h3>Feature</h3>
<p><a href="https://docs.cloud.google.com/bigquery/docs/conversational-analytics">Conversational analytics</a>
now supports <code>AI.TRANSLATE</code>.</p>
<h3>Change</h3>
<p>Updated console layout for Montr\u00e9al region.</p>
]]></content>
  </entry>
</feed>
"""


class FeedParserTests(unittest.TestCase):
    def test_parse_atom_feed_splits_updates(self) -> None:
        parsed = parse_atom_feed(SAMPLE_XML)
        self.assertEqual(parsed["total_entries"], 1)
        self.assertEqual(parsed["total_updates"], 2)
        self.assertEqual(parsed["categories"], ["Feature", "Change"])

        entry = parsed["entries"][0]
        self.assertEqual(entry["date"], "December 17, 2026")
        self.assertEqual(len(entry["updates"]), 2)
        self.assertEqual(entry["updates"][0]["category"], "Feature")
        self.assertIn("AI.TRANSLATE", entry["updates"][0]["text"])
        self.assertEqual(entry["updates"][1]["category"], "Change")
        self.assertIn("Montréal", entry["updates"][1]["text"])

    def test_sanitize_html_strips_scripts_and_unsafe_links(self) -> None:
        dirty = (
            '<p onclick="alert(1)">Hello <script>alert(1)</script>'
            '<a href="javascript:alert(1)">bad</a> '
            '<a href="/bigquery/docs/test">good</a></p>'
        )
        cleaned = sanitize_html(dirty)
        self.assertNotIn("<script", cleaned)
        self.assertNotIn("onclick", cleaned)
        self.assertNotIn("javascript:", cleaned)
        self.assertIn('href="https://docs.cloud.google.com/bigquery/docs/test"', cleaned)
        self.assertIn('rel="noopener noreferrer"', cleaned)


class FlaskAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = app.test_client()

    def test_index_serves_html(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("BigQuery Release Notes", html)
        self.assertIn("refresh-btn", html)
        self.assertIn("tweet-intent-link", html)

    @patch("app.fetch_release_notes")
    def test_api_release_notes_success(self, mock_fetch) -> None:
        mock_fetch.return_value = parse_atom_feed(SAMPLE_XML)
        resp = self.client.get("/api/release-notes")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["total_updates"], 2)
        self.assertEqual(data["entries"][0]["updates"][0]["category"], "Feature")

    @patch("app.fetch_release_notes")
    def test_api_release_notes_upstream_error(self, mock_fetch) -> None:
        mock_fetch.side_effect = URLError("network down")
        resp = self.client.get("/api/release-notes")
        self.assertEqual(resp.status_code, 502)
        data = resp.get_json()
        self.assertIn("error", data)


if __name__ == "__main__":
    unittest.main()
