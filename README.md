# BigQuery Release Notes Viewer

A lightweight Python Flask + vanilla HTML/CSS/JavaScript web application that fetches the official [BigQuery Release Notes Atom XML feed](https://docs.cloud.google.com/feeds/bigquery-release-notes.xml), splits each release date into individual categorized updates, lets you refresh on demand with a spinner, and allows you to select any specific update to draft and share a Tweet.

## Setup & Run

```powershell
cd C:\Users\User\bigquery-release-notes
.\.venv\Scripts\python.exe app.py
```

Then open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

## Run Tests

```powershell
cd C:\Users\User\bigquery-release-notes
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
