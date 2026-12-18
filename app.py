"""Flask web application for viewing and tweeting BigQuery release notes."""

from __future__ import annotations

import os
from urllib.error import HTTPError, URLError
import xml.etree.ElementTree as ET

from flask import Flask, jsonify, render_template

from feed_parser import fetch_release_notes

app = Flask(__name__)


@app.get("/")
def index():
    """Render the single-page release notes viewer."""
    return render_template("index.html")


@app.get("/api/release-notes")
def api_release_notes():
    """Fetch live BigQuery release notes from the official Atom XML feed."""
    try:
        payload = fetch_release_notes()
        return jsonify(payload)
    except HTTPError as exc:
        return (
            jsonify(
                {
                    "error": f"Upstream feed returned HTTP {exc.code}.",
                }
            ),
            502,
        )
    except (URLError, TimeoutError) as exc:
        return (
            jsonify(
                {
                    "error": f"Could not reach BigQuery release notes feed: {exc.reason if hasattr(exc, 'reason') else exc}",
                }
            ),
            502,
        )
    except ET.ParseError:
        return (
            jsonify(
                {
                    "error": "Received invalid XML from the BigQuery release notes feed.",
                }
            ),
            502,
        )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=False)
