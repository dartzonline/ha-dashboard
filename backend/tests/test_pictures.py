"""The household's own device pictures."""

import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app import pictures


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(pictures, "data_file", lambda name: tmp_path / name)
    monkeypatch.setattr(pictures, "DEFAULTS", tmp_path / "defaults")
    app = FastAPI()
    app.include_router(pictures.router)
    return TestClient(app)


def png(size=(400, 300), subject=None, mode="RGBA"):
    image = Image.new(mode, size, (0, 0, 0, 0) if mode == "RGBA" else (90, 90, 90))
    if subject:
        ImageDraw.Draw(image).ellipse(subject, fill=(120, 120, 120, 255))
    out = io.BytesIO()
    image.save(out, "PNG")
    return {"file": ("car.png", out.getvalue(), "image/png")}


def test_a_cutout_keeps_its_transparency_and_loses_its_margin(client):
    assert client.get("/api/pictures").json() == dict.fromkeys(pictures.SLOTS)
    saved = client.post("/api/pictures/car", files=png(subject=(100, 50, 299, 199))).json()["car"]
    assert (saved["cutout"], saved["width"], saved["height"]) == (True, 200, 150)
    shown = client.get("/api/pictures/car")
    assert shown.headers["content-type"] == "image/webp"
    assert client.delete("/api/pictures/car").json() == dict.fromkeys(pictures.SLOTS)
    assert client.get("/api/pictures/car").status_code == 404


def test_a_plain_photo_is_shrunk_to_the_panel(client):
    saved = client.post("/api/pictures/car", files=png((3200, 1800), mode="RGB")).json()["car"]
    assert (saved["cutout"], saved["width"]) == (False, 1600)


def test_only_real_pictures_and_known_names(client):
    assert client.post("/api/pictures/car", files={"file": ("x.png", b"nope", "image/png")}).status_code == 400
    assert client.post("/api/pictures/car", files={"file": ("x.svg", b"<svg/>", "image/svg+xml")}).status_code == 400
    assert client.post("/api/pictures/car", files=png()).status_code == 400  # nothing but transparency
    assert client.post("/api/pictures/..%2Fmodes", files=png()).status_code in (404, 405)
    assert client.get("/api/pictures/boat").status_code == 404


def test_the_panel_comes_with_a_cut_out_car():
    assert pictures._describe(pictures.DEFAULTS / "car.webp")["cutout"] is True


def test_removing_the_own_picture_brings_the_default_back(client, tmp_path):
    (tmp_path / "defaults").mkdir()
    (tmp_path / "defaults" / "car.webp").write_bytes(pictures.process(png((60, 40), mode="RGB")["file"][1]))
    assert client.get("/api/pictures").json()["car"]["width"] == 60
    assert client.get("/api/pictures/car").status_code == 200
    assert client.post("/api/pictures/car", files=png((90, 40), mode="RGB")).json()["car"]["width"] == 90
    assert client.delete("/api/pictures/car").json()["car"]["width"] == 60
