from datetime import date, timedelta

RULES_VERSION = "PCD-ATC-003-v2-2025-06-18"
SOURCE = "PCD-ATC-003, versión 2, 18/06/2025, tabla 1 (pp. 1-2) y tabla 2 (p. 4)"

RULES = {
    "NNA": ("Peticiones de niños, niñas y adolescentes", 5),
    "GENERAL": ("Petición de interés general", 15),
    "PARTICULAR": ("Petición de interés particular", 15),
    "QUEJA": ("Queja", 15),
    "RECLAMO": ("Reclamo", 15),
    "SUGERENCIA": ("Sugerencia", 15),
    "DENUNCIA": ("Denuncia por presuntos actos de corrupción", 15),
    "FELICITACION": ("Felicitación", 15),
    "INFORMACION": ("Solicitud de acceso a la información", 10),
    "COPIA": ("Solicitud de copia", 10),
    "CONSULTA": ("Consulta", 30),
    "TRASLADO": ("Traslado por no competencia", 5),
}


def calculate_deadline(received: date, days: int, holidays: set[date]) -> date:
    if days < 1:
        raise ValueError("El plazo debe ser positivo")
    current = received
    counted = 0
    while counted < days:
        current += timedelta(days=1)
        if current.weekday() < 5 and current not in holidays:
            counted += 1
    return current


def business_days_remaining(today: date, due: date, holidays: set[date]) -> int:
    if due < today:
        return -business_days_remaining(due, today, holidays)
    current = today
    total = 0
    while current < due:
        current += timedelta(days=1)
        if current.weekday() < 5 and current not in holidays:
            total += 1
    return total
