"""Plantilla reutilizable e importación de CV desde PDF. Sin red: Gemini se simula."""
import base64
import json
import os
from pathlib import Path

os.environ["MOCK_LLM"] = "1"
os.environ.pop("API_KEY", None)

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import cv_import, main  # noqa: E402

client = TestClient(main.app)
ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = json.loads((ROOT / "examples" / "cv.example.json").read_text(encoding="utf-8"))
FAKE_PDF = b"%PDF-1.4\n% fake cv\n"
_RealAsyncClient = httpx.AsyncClient


@pytest.fixture
def example_cv():
    """Carga el CV de ejemplo y restaura el original al terminar."""
    original = main.CV
    main.set_cv(EXAMPLE)
    yield EXAMPLE
    main.set_cv(original)


def test_ui_has_no_hardcoded_person():
    html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    assert "Mario" not in html and "toiram" not in html and "/profile.json" in html


def test_profile_and_agent_card_come_from_the_cv(example_cv):
    p = client.get("/profile.json").json()
    assert p["name"] == "Alex Rivera"
    assert p["title"].startswith("Backend Engineer")
    assert {l["label"] for l in p["links"]} == {"LinkedIn", "GitHub"}
    assert p["questions"] == example_cv["preguntas_sugeridas"]
    card = client.get("/.well-known/agent-card.json").json()
    assert "Alex Rivera" in card["name"] and "Alex Rivera" in card["description"]
    assert "Alex Rivera" in main.SYSTEM_PROMPT and "Momio" not in main.SYSTEM_PROMPT


def test_default_questions_and_no_email_links():
    p = main.build_profile({"nombre": "Ana", "contacto_publico": {"email": "ana@x.com", "github": "https://github.com/ana"}})
    assert p["questions"] == main.DEFAULT_QUESTIONS
    assert p["links"] == [{"label": "GitHub", "url": "https://github.com/ana"}]


def test_example_cv_passes_privacy_rules():
    assert cv_import.normalize(json.loads(json.dumps(EXAMPLE)))["nombre"] == "Alex Rivera"


def test_scrub_removes_private_data_but_keeps_urls_dates_and_dois():
    cv = cv_import.normalize({
        "nombre": "Ana López",
        "email": "ana@example.com",
        "telefono": "+52 55 1234 5678",
        "direccion": "Calle 1, CDMX",
        "contacto_publico": {"linkedin": "https://linkedin.com/in/ana", "correo": "ana@example.com",
                             "telefono": "5512345678", "whatsapp": "https://wa.me/5215512345678"},
        "resumen": "Escríbeme a ana@example.com o al (55) 1234-5678. Ingeniera desde 2015 - 2020.",
        "experiencia": [{"organizacion": "ACME", "periodo": "2015 - 2020",
                         "logros": ["Paper DOI 10.1109/ICSGSC50906.2020.9248546", "https://github.com/ana/repo123456789"]}],
    })
    text = json.dumps(cv, ensure_ascii=False)
    assert "@" not in text and "1234-5678" not in text and "1234 5678" not in text and "Calle" not in text
    assert cv["contacto_publico"] == {"linkedin": "https://linkedin.com/in/ana"}
    assert "2015 - 2020" in cv["resumen"]
    assert "10.1109/ICSGSC50906.2020.9248546" in text and "repo123456789" in text
    assert cv["proyectos"] == [] and cv["habilidades"] == {}


@pytest.mark.parametrize("bad", [{}, {"nombre": ""}, {"nombre": "Ana"}, ["no", "dict"]])
def test_normalize_rejects_empty_results(bad):
    with pytest.raises(cv_import.ConversionError):
        cv_import.normalize(bad)


def test_pdf_is_sent_to_gemini_and_result_is_cleaned(monkeypatch):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        answer = {"nombre": "Ana", "titulo_profesional": "Data Analyst", "email": "ana@x.com",
                  "formacion": [{"institucion": "UNAM", "titulo": "Actuaría", "periodo": "2018 - 2022"}]}
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]})

    monkeypatch.delenv("MOCK_LLM", raising=False)
    monkeypatch.setattr(cv_import.httpx, "AsyncClient",
                        lambda **kw: _RealAsyncClient(transport=httpx.MockTransport(handler), **kw))
    import asyncio
    cv = asyncio.run(cv_import.pdf_to_cv(FAKE_PDF, api_key="k", models=["m1"]))
    assert cv["nombre"] == "Ana" and "email" not in cv
    part = seen["body"]["contents"][0]["parts"][0]["inline_data"]
    assert part["mime_type"] == "application/pdf" and base64.b64decode(part["data"]) == FAKE_PDF
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert "m1:generateContent" in seen["url"]


def test_non_pdf_is_rejected():
    import asyncio
    with pytest.raises(cv_import.ConversionError):
        asyncio.run(cv_import.pdf_to_cv(b"hello"))


def test_setup_is_off_by_default():
    assert client.get("/setup").status_code == 404
    assert client.post("/setup/convert", json={"pdf_base64": ""}).status_code == 404
    assert client.post("/setup/save", json={"cv": EXAMPLE}).status_code == 404


def test_setup_flow_converts_and_saves(monkeypatch, tmp_path):
    original = main.CV
    target = tmp_path / "cv.public.json"
    monkeypatch.setattr(main, "SETUP_MODE", True)
    monkeypatch.setattr(main, "CV_PATH", target)
    try:
        assert "text/html" in client.get("/setup").headers["content-type"]
        r = client.post("/setup/convert", json={"pdf_base64": base64.b64encode(FAKE_PDF).decode()})
        assert r.status_code == 200
        cv = r.json()["cv"]
        cv["resumen"] = "Contact: alex@mail.com"
        r = client.post("/setup/save", json={"cv": cv})
        assert r.status_code == 200
        saved = json.loads(target.read_text(encoding="utf-8"))
        assert saved["nombre"] == "Alex Rivera" and "@" not in json.dumps(saved)
        assert client.get("/profile.json").json()["name"] == "Alex Rivera"
        assert client.post("/setup/convert", json={"pdf_base64": base64.b64encode(b"nope").decode()}).status_code == 422
        assert client.post("/setup/save", json={"cv": {"nombre": ""}}).status_code == 422
    finally:
        main.set_cv(original)
