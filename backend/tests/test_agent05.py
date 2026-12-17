from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agents.knowledge.ingest import clean, extract_records, normalize
from app.agents.knowledge.rules import simulate
from app.main import app

DOCUMENT_ROOT = Path(r"C:\Users\Usuario\Downloads")


def test_case_guidance_preserves_context_and_human_review():
    with_address = simulate("Habitante de calle en un cambuche", exact_address=True)
    without_address = simulate("Habitante de calle en un cambuche", exact_address=False)
    unknown = simulate("Habitante de calle en un cambuche")
    assert [item["name"] for item in with_address["alternatives"]] == ["Subdirección Local"]
    assert [item["name"] for item in without_address["alternatives"]] == ["Subdirección para la Adultez"]
    assert len(unknown["alternatives"]) == 2 and unknown["questions"]
    assert all(not result["action_executed"] and result["human_validation_required"] for result in (with_address, without_address, unknown))


def test_distinct_payments_and_sisben():
    youth = simulate("Pagos de Jóvenes con Oportunidades")
    disability = simulate("Pagos de discapacidad")
    sisben = simulate("Novedad del Sisbén")
    assert youth["alternatives"][0]["name"] == "Subdirección para la Juventud"
    assert disability["alternatives"][0]["name"] == "Subdirección para la Discapacidad"
    assert sisben["alternatives"][0]["name"] == "Secretaría de Planeación"


def test_sensitive_data_redaction_and_normalization():
    assert normalize("Sisbén") == "sisben"
    text = clean("validar primero con PersonaA o PersonaB: abc@example.com, 300 123 4567")
    assert "PersonaA" not in text and "PersonaB" not in text and "example.com" not in text and "300 123" not in text


def test_agent05_requires_login():
    with TestClient(app) as client:
        assert client.get("/api/v1/agent05/dashboard").status_code == 401
        assert client.post("/api/v1/agent05/documents/import").status_code == 401


@pytest.mark.skipif(not all((DOCUMENT_ROOT / name).is_file() for name in ("matrix.pdf", "entidad.pdf", "tips.pdf")), reason="Documentos locales no disponibles")
def test_authorized_documents_extract_traceable_records():
    matrix, matrix_pages = extract_records("matrix.pdf", (DOCUMENT_ROOT / "matrix.pdf").read_bytes())
    entities, entity_pages = extract_records("entidad.pdf", (DOCUMENT_ROOT / "entidad.pdf").read_bytes())
    tips, tips_pages = extract_records("tips.pdf", (DOCUMENT_ROOT / "tips.pdf").read_bytes())
    assert (matrix_pages, entity_pages, tips_pages) == (5, 17, 8)
    assert (len(matrix), len(entities), len(tips)) == (27, 24, 14)
    assert any("control interno" == normalize(item.title) for item in matrix)
    assert any("control disciplinario interno" in normalize(item.title) for item in matrix)
    assert any(item.status == "no_vigente" and item.page == 2 for item in matrix)
    assert any("planeacion" in normalize(item.title) and "sisben" in normalize(item.content) for item in entities)
    assert all(item.page >= 1 and item.key for item in matrix + entities + tips)
    assert any("persona designada" in normalize(item.content) for item in entities)
