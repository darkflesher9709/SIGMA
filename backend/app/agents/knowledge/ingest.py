"""Extract table records without treating the supplied PDFs as validated policy."""

import hashlib
import io
import re
import unicodedata
from dataclasses import dataclass

import pdfplumber

DOCUMENTS = {"matrix.pdf": "dependency", "dependencias y entidades.pdf": "dependency", "entidad.pdf": "entity", "tips.pdf": "rule"}
REVIEWED_ENTITY_SHA256 = "bb66b71d5eb204103287328774b608e0f791d835c90444dd0269fbaf086d089a"
PERSONAL_PATTERNS = (
    (re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"), "[correo omitido]"),
    (re.compile(r"(?<!\d)(?:\+?57\s*)?3\d{2}[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)"), "[teléfono omitido]"),
    (re.compile(r"(?<!\d)\d{7,12}(?!\d)"), "[identificador omitido]"),
    (re.compile(r"(?i)\bvalidar primero con\s+[a-záéíóúñ]+\s+o\s+[a-záéíóúñ]+\b"), "validar primero con la persona designada"),
)


@dataclass(frozen=True)
class ExtractedRecord:
    key: str
    kind: str
    page: int
    row: int
    title: str
    content: str
    confusion: str
    exclusion: str
    status: str


def clean(value: str | None) -> str:
    text = re.sub(r"\s+", " ", value or "").strip()
    for pattern, replacement in PERSONAL_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def _present(value: str) -> str:
    return "" if normalize(value) in {"pendiente informacion", "0", "-"} else value


def extract_records(filename: str, data: bytes) -> tuple[list[ExtractedRecord], int]:
    if filename not in DOCUMENTS:
        raise ValueError("Solo se admiten DEPENDENCIAS Y ENTIDADES.pdf, matrix.pdf, entidad.pdf y tips.pdf")
    if len(data) > 25 * 1024 * 1024 or not data.startswith(b"%PDF-"):
        raise ValueError("El archivo debe ser PDF y tener menos de 25 MB")
    kind = DOCUMENTS[filename]
    extracted: list[ExtractedRecord] = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page_number, page in enumerate(pdf.pages, 1):
            for table in page.extract_tables():
                for row_number, raw in enumerate(table, 1):
                    cells = [clean(cell) for cell in raw]
                    if len(cells) < 2 or not any(cells):
                        continue
                    title = cells[0].strip('" ')
                    if normalize(title) in {"dependencias", "entidad", "tips"} or not title:
                        # A blank name may be a continuation of the preceding page.
                        if not title and extracted and kind == "dependency" and any(cells[1:]):
                            previous = extracted[-1]
                            extracted[-1] = ExtractedRecord(
                                previous.key, previous.kind, previous.page, previous.row,
                                previous.title, clean(previous.content + " " + cells[1]),
                                clean(previous.confusion + " " + (cells[2] if len(cells) > 2 else "")),
                                clean(previous.exclusion + " " + (cells[3] if len(cells) > 3 else "")),
                                previous.status,
                            )
                        continue
                    content = cells[1]
                    if not content:
                        continue
                    confusion = _present(cells[2]) if kind == "dependency" and len(cells) > 2 else ""
                    exclusion = _present(cells[3]) if kind == "dependency" and len(cells) > 3 else ""
                    status = "no_vigente" if "inspeccion y vigilancia" in normalize(title) else "pendiente"
                    if "no tiene vigencia" in normalize(content):
                        status = "no_vigente"
                    key = hashlib.sha256(f"{kind}:{page_number}:{row_number}:{title}".encode()).hexdigest()[:20]
                    extracted.append(ExtractedRecord(key, kind, page_number, row_number, title, content, confusion, exclusion, status))
        if kind == "entity" and hashlib.sha256(data).hexdigest() == REVIEWED_ENTITY_SHA256:
            # These entries sit outside the table borders in the source pages.
            for page_number, title, content in (
                (5, "SECRETARÍA DE LA MUJER", "Orientación y asesoría jurídica; atención psicosocial; atención a mujeres víctimas de violencia; Casas de Igualdad de Oportunidades; Línea Púrpura; prevención y atención de violencias contra las mujeres; orientación para autonomía económica; violencia de género con énfasis sexual y feminicidio."),
                (6, "SECRETARÍA DISTRITAL DE GOBIERNO", "Alcaldías; vecinos ruidosos; orientación jurídica; atención a víctimas del conflicto armado; derechos humanos; participación ciudadana; atención a comunidades; mediación y resolución de conflictos; propiedad horizontal; inspección, vigilancia y control; personerías jurídicas; juntas de acción comunal; prevención y atención de emergencias sociales; ayudas técnicas."),
            ):
                page_text = normalize(clean(pdf.pages[page_number - 1].extract_text() or ""))
                if normalize("mujer" if page_number == 5 else "gobierno") not in page_text:
                    continue
                key = hashlib.sha256(f"entity:{page_number}:0:{title}".encode()).hexdigest()[:20]
                extracted.append(ExtractedRecord(key, kind, page_number, 0, title, content, "", "", "pendiente"))
        return extracted, len(pdf.pages)
