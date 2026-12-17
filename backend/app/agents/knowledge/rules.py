"""Conservative, sourced case guidance. Never assigns or closes a real case."""

from app.agents.knowledge.ingest import normalize


def simulate(text: str, exact_address: bool | None = None) -> dict:
    q = normalize(text)
    alternatives: list[dict[str, str]] = []
    questions: list[str] = []

    if any(word in q for word in ("habitante de calle", "habitabilidad en calle", "cambuche", "indigente")):
        if exact_address is True:
            alternatives.append({"name": "Subdirección Local", "reason": "El reporte incluye dirección exacta.", "source": "tips.pdf · página 1"})
        elif exact_address is False:
            alternatives.append({"name": "Subdirección para la Adultez", "reason": "El reporte indica que no hay dirección exacta.", "source": "tips.pdf · página 1"})
        else:
            questions.append("¿Se conoce una dirección exacta del lugar reportado?")
            alternatives.extend([
                {"name": "Subdirección Local", "reason": "Si existe dirección exacta.", "source": "tips.pdf · página 1"},
                {"name": "Subdirección para la Adultez", "reason": "Si no existe dirección exacta.", "source": "tips.pdf · página 1"},
            ])
    if "jovenes con oportunidades" in q:
        alternatives.append({"name": "Subdirección para la Juventud", "reason": "La fuente distingue los pagos de este programa.", "source": "tips.pdf · página 1"})
    if "pago" in q and "discapacidad" in q:
        alternatives.append({"name": "Subdirección para la Discapacidad", "reason": "La fuente distingue pagos de discapacidad.", "source": "tips.pdf · página 1"})
    if "sisben" in q:
        alternatives.append({"name": "Secretaría de Planeación", "reason": "Novedades o puntaje de Sisbén.", "source": "entidad.pdf · páginas 5-6"})
    if "control interno" in q:
        questions.append("Antes de asignar, consulta al designado de BTE según la nota de la matriz.")
        if any(word in q for word in ("disciplin", "sancion", "falta", "conducta de servidor")):
            alternatives.append({"name": "Control Disciplinario Interno", "reason": "La solicitud parece buscar responsabilidad individual.", "source": "matrix.pdf · página 1"})
        if any(word in q for word in ("auditoria", "evaluacion", "seguimiento")):
            alternatives.append({"name": "Control Interno", "reason": "La solicitud parece referirse a evaluación independiente.", "source": "matrix.pdf · página 1"})
        if not alternatives:
            alternatives.extend([
                {"name": "Control Interno", "reason": "Evaluación, seguimiento o auditoría.", "source": "matrix.pdf · página 1"},
                {"name": "Control Disciplinario Interno", "reason": "Posibles faltas individuales.", "source": "matrix.pdf · página 1"},
            ])
    if "cierre por no peticion" in q:
        questions.append("La nota de cierre es orientación pendiente de validación humana. No se ejecuta ningún cierre.")
    if not alternatives:
        questions.append("No hay evidencia suficiente en las reglas estructuradas; consulta la biblioteca y valida con una persona.")
    return {"alternatives": alternatives, "questions": questions, "human_validation_required": True, "action_executed": False}
