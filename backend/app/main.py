from datetime import date
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agents.deadlines.rules import (
    RULES,
    RULES_VERSION,
    SOURCE,
    business_days_remaining,
    calculate_deadline,
)
from app.agents.knowledge.store import documents as knowledge_documents
from app.agents.knowledge.store import import_document as import_knowledge_document
from app.agents.knowledge.store import migrate as migrate_knowledge
from app.api.agent05 import router as agent05_router
from app.api.pdf_tools import router as pdf_tools_router
from app.core.config import get_settings
from app.repositories.accounts import connect as database_connect
from app.repositories.accounts import migrate as migrate_database
from app.security.auth import get_account, make_token, require_user, verify_password

settings = get_settings()
backend_dist = Path(__file__).resolve().parent / "static"
frontend_dist = backend_dist if (backend_dist / "index.html").is_file() else Path(__file__).resolve().parents[2] / "front" / "dist"
app = FastAPI(title="SIAC IA v1.0", description="Plataforma independiente de demostración. No oficial.", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False, allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"])
app.include_router(pdf_tools_router)
app.include_router(agent05_router)
if settings.database_url:
    @app.on_event("startup")
    def initialize_database() -> None:
        migrate_database()
        migrate_knowledge()
        seed_dir = Path(__file__).resolve().parent / "knowledge_seed"
        if seed_dir.is_dir():
            imported = {item["slug"] for item in knowledge_documents() if item["is_current"]}
            for filename in ("matrix.pdf", "entidad.pdf", "tips.pdf"):
                source = seed_dir / filename
                if source.is_file() and filename not in imported:
                    import_knowledge_document(filename, source.read_bytes())
if settings.sigma_serve_frontend and (frontend_dist / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="frontend-assets")


class LoginRequest(BaseModel):
    username: str = Field(min_length=5, max_length=30)
    password: str = Field(min_length=1, max_length=200)


class ClassifyRequest(BaseModel):
    text: str = Field(min_length=15, max_length=10000)


class DeadlineRequest(BaseModel):
    received: date
    type: str
    holidays: list[date] = Field(default_factory=list, max_length=100)
    today: date | None = None


class QualityRequest(BaseModel):
    petition: str = Field(min_length=10, max_length=10000)
    response: str = Field(min_length=10, max_length=10000)


class AnalyticsRequest(BaseModel):
    rows: list[dict[str, Any]] = Field(default_factory=list, max_length=1000)


class KnowledgeRequest(BaseModel):
    question: str = Field(min_length=5, max_length=1000)


AGENTS = [
    {"id": "classify", "name": "Agente 01 · Clasificación", "description": "Clasificación sugerida", "status": "Simulación"},
    {"id": "deadlines", "name": "Agente 02 · Vencimientos", "description": "Cálculo determinista de plazos", "status": "Operativo"},
    {"id": "quality", "name": "Agente 03 · Calidad", "description": "Revisión orientativa", "status": "Simulación"},
    {"id": "analytics", "name": "Agente 04 · Análisis", "description": "Análisis de datos de prueba", "status": "Demostración"},
    {"id": "knowledge", "name": "Agente 05 · Conocimiento", "description": "Centro de conocimiento documental", "status": "Pendiente de validación"},
]


@app.get("/", include_in_schema=False)
async def home() -> Response:
    if settings.sigma_serve_frontend and (frontend_dist / "index.html").is_file():
        return FileResponse(frontend_dist / "index.html")
    return RedirectResponse(url="/docs", status_code=307)


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> Response:
    return Response(status_code=204)


@app.get("/api/v1/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": "1.0.0", "mode": "local-demo"}


@app.get("/api/v1/health/database")
def database_health() -> dict[str, str]:
    if not get_settings().database_url:
        raise HTTPException(503, "Base de datos no configurada")
    try:
        with database_connect() as connection:
            connection.execute("SELECT 1").fetchone()
    except Exception as exc:
        raise HTTPException(503, "Base de datos no disponible") from exc
    return {"status": "ok", "database": "postgresql"}


@app.get("/api/v1/health/knowledge")
def knowledge_health() -> dict[str, str]:
    current = {item["slug"] for item in knowledge_documents() if item["is_current"]}
    return {"status": "ready" if {"matrix.pdf", "entidad.pdf", "tips.pdf"} <= current else "waiting"}


@app.post("/api/v1/auth/login")
async def login(body: LoginRequest) -> dict[str, str]:
    config = get_settings()
    if not config.sigma_session_secret:
        raise HTTPException(503, "Configura las credenciales locales en backend/.env")
    # Verificar siempre la contraseña para evitar diferencias de tiempo entre usuarios.
    account = get_account(body.username)
    valid_password = verify_password(body.password, account[0] if account else config.sigma_password_hash)
    if not account or not valid_password:
        raise HTTPException(401, "Cédula o contraseña incorrecta")
    return {"access_token": make_token(body.username, config.sigma_session_secret), "token_type": "bearer", "name": account[1], "message": f"{account[1]} ingresó"}


@app.get("/api/v1/agents", dependencies=[Depends(require_user)])
async def agents() -> list[dict[str, str]]:
    return AGENTS


@app.get("/api/v1/dashboard", dependencies=[Depends(require_user)])
async def dashboard() -> dict[str, Any]:
    return {
        "demo": True,
        "counts": {"total": 128, "pending": 24, "in_progress": 38, "resolved": 66, "due_soon": 9, "overdue": 3},
        "compliance": 91.4,
        "by_type": [{"name": "Interés general", "value": 42}, {"name": "Información", "value": 31}, {"name": "Queja", "value": 22}, {"name": "Consulta", "value": 18}, {"name": "Otros", "value": 15}],
        "by_status": [{"name": "Pendientes", "value": 24}, {"name": "En trámite", "value": 38}, {"name": "Resueltas", "value": 66}],
        "activity": ["Petición DEMO-0128 registrada", "Respuesta DEMO-0104 revisada", "Alerta DEMO-0092 próxima a vencer"],
    }


@app.post("/api/v1/agents/classify", dependencies=[Depends(require_user)])
async def classify(body: ClassifyRequest) -> dict[str, Any]:
    text = body.text.lower()
    keywords = [("CONSULTA", ["concepto", "orientación", "consulta"]), ("COPIA", ["copia", "copias"]), ("INFORMACION", ["información", "documento", "datos"]), ("QUEJA", ["queja", "funcionario"]), ("RECLAMO", ["reclamo", "servicio"]), ("SUGERENCIA", ["sugerencia", "propongo"]), ("FELICITACION", ["felicitación", "agradezco"])]
    rule = next((key for key, words in keywords if any(word in text for word in words)), "GENERAL")
    name, days = RULES[rule]
    return {"demo": True, "type": rule, "label": name, "subject": body.text[:90], "summary": body.text[:240], "priority": "Revisión humana requerida", "suggested_area": "Sin evidencia suficiente para sugerir dependencia", "days": days, "reason": "Sugerencia por palabras clave; confirma tipología y competencia manualmente.", "source": SOURCE, "human_validation_required": True}


@app.post("/api/v1/agents/deadlines", dependencies=[Depends(require_user)])
async def deadlines(body: DeadlineRequest) -> dict[str, Any]:
    if body.type not in RULES:
        raise HTTPException(422, "Tipología no configurada")
    name, days = RULES[body.type]
    holidays = set(body.holidays)
    due = calculate_deadline(body.received, days, holidays)
    today = body.today or date.today()
    remaining = business_days_remaining(today, due, holidays)
    return {"type": body.type, "label": name, "business_days": days, "received": body.received, "due": due, "remaining_business_days": remaining, "status": "Vencida" if remaining < 0 else "Próxima a vencer" if remaining <= 3 else "En plazo", "rules_version": RULES_VERSION, "source": SOURCE, "holidays_configured": len(holidays), "notice": "Resultado orientativo. Confirma festivos aplicables y validación institucional."}


@app.post("/api/v1/agents/quality", dependencies=[Depends(require_user)])
async def quality(body: QualityRequest) -> dict[str, Any]:
    return {"demo": True, "orientative": True, "criteria": [{"name": "Oportunidad", "result": "No verificable sin fechas y evidencia"}, {"name": "Claridad", "result": "Revisión humana requerida"}, {"name": "Coherencia", "result": "Comparar petición y borrador manualmente"}, {"name": "Calidez", "result": "Revisión humana requerida"}, {"name": "Manejo del sistema", "result": "No verificable sin trazabilidad"}], "suggestions": ["Verifica que cada solicitud tenga respuesta expresa.", "Usa lenguaje claro y una despedida respetuosa."], "source": "PCD-ATC-003 v2, numeral 3.2.4 (pp. 4-5)", "sent": False}


@app.post("/api/v1/agents/analytics", dependencies=[Depends(require_user)])
async def analytics(body: AnalyticsRequest) -> dict[str, Any]:
    if not body.rows:
        return {"demo": True, "total": 0, "missing": 0, "duplicates": 0, "by_status": {}, "preview": []}
    normalized = [tuple(sorted((key, str(value)) for key, value in row.items())) for row in body.rows]
    statuses: dict[str, int] = {}
    for row in body.rows:
        state = str(row.get("estado", "Sin estado"))
        statuses[state] = statuses.get(state, 0) + 1
    return {"demo": True, "total": len(body.rows), "missing": sum(value in (None, "") for row in body.rows for value in row.values()), "duplicates": len(normalized) - len(set(normalized)), "by_status": statuses, "preview": body.rows[:10]}


@app.post("/api/v1/agents/knowledge", dependencies=[Depends(require_user)])
async def knowledge(body: KnowledgeRequest) -> dict[str, Any]:
    q = body.question.lower()
    if any(word in q for word in ["plazo", "término", "días", "vence"]):
        answer = "El procedimiento establece 5 días hábiles para peticiones de niños, niñas y adolescentes; 10 para información y copias; 15 para peticiones generales y otras modalidades; 30 para consultas. El conteo general inicia el día hábil siguiente de la recepción."
        reference = "PCD-ATC-003 v2, numeral 3.2, tabla 1, páginas 1-2"
    elif any(word in q for word in ["calidad", "respuesta", "criterio"]):
        answer = "Los criterios de calidad mencionados son oportunidad, claridad, coherencia, calidez y manejo del sistema."
        reference = "PCD-ATC-003 v2, numeral 3.2.4, páginas 4-5"
    else:
        answer = "No encuentro evidencia suficiente en los fragmentos verificados para responder esta consulta. Revisa el documento y valida la interpretación."
        reference = "Sin referencia específica"
    return {"demo": True, "answer": answer, "reference": reference, "kind": "Resumen documental guiado" if reference != "Sin referencia específica" else "Sin evidencia suficiente", "source_file": "20250618_pcd_atc_003_v2_procedimiento_tramite_de_peticiones_ciudadanas.pdf"}


@app.get("/{path:path}", include_in_schema=False)
async def frontend_page(path: str) -> FileResponse:
    if not settings.sigma_serve_frontend or not (frontend_dist / "index.html").is_file() or path.startswith("api/") or "." in path:
        raise HTTPException(404, "Página no encontrada")
    return FileResponse(frontend_dist / "index.html")
