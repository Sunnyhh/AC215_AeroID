"""The one-container site: React pages and the API from the same server (site.py)."""

import pytest
from fastapi.testclient import TestClient

from aeroid_app.api import app as api
from aeroid_app.site import create_site


@pytest.fixture
def site(tmp_path):
    """A stand-in for the built React pages: index.html plus one asset."""
    (tmp_path / "index.html").write_text("<!doctype html><title>AeroID pages</title>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log('aeroid')")
    (tmp_path.parent / "secret.txt").write_text("outside the folder")
    with TestClient(create_site(api, tmp_path)) as client:  # also runs the API's startup
        yield client


def test_home_and_page_addresses_serve_the_react_page(site):
    for path in ("/", "/hangar", "/contribute", "/no/such/page"):
        r = site.get(path)
        assert r.status_code == 200 and "AeroID pages" in r.text


def test_built_files_are_served(site):
    r = site.get("/assets/app.js")
    assert r.status_code == 200 and "aeroid" in r.text


def test_api_is_reachable_under_api_and_at_health(site):
    assert site.get("/api/health").json()["status"] == "ok"
    assert site.get("/health").json()["status"] == "ok"
    assert site.get("/api/catalog").status_code == 200
    assert site.get("/api/").json()["service"] == "aeroid-api"


def test_api_docs_load_under_both_addresses(site):
    assert site.get("/docs").status_code == 200
    assert site.get("/openapi.json").json()["info"]["title"] == "AeroID API"
    assert site.get("/api/openapi.json").json()["info"]["title"] == "AeroID API"


def test_unknown_api_address_is_not_answered_with_the_page(site):
    r = site.get("/api/no-such-endpoint")
    assert r.status_code == 404 and "AeroID pages" not in r.text


def test_post_outside_the_api_is_rejected(site):
    assert site.post("/hangar").status_code == 404


def test_files_outside_the_folder_are_not_served(site):
    r = site.get("/%2e%2e/secret.txt")
    assert "outside the folder" not in r.text


def test_missing_pages_folder_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        create_site(api, tmp_path / "missing")
