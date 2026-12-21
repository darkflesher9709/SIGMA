# SIAC IA v1.0

Para compartir la plataforma dentro de la red del trabajo, consulta [despliegue interno](docs/despliegue-interno.md).
Para publicar la interfaz de demostración en GitHub Pages, consulta [GitHub Pages](docs/github-pages.md).
Para desplegar frontend y backend juntos en una dirección HTTPS, consulta [FastAPI Cloud y Neon](docs/fastapi-cloud.md).

**Plataforma SIAC IA** · Inteligencia que transforma procesos.

Plataforma local e independiente de demostración. No es una aplicación oficial de la Secretaría Distrital de Integración Social ni se conecta a Bogotá te Escucha o AZ Digital. Usa solamente ejemplos ficticios. Toda clasificación, interpretación y decisión administrativa requiere validación humana.

## Estado de esta primera fase

- Backend FastAPI con Swagger en `/docs`, autenticación, panel general, Agente 05 y herramientas PDF.
- Frontend React, Vite y TypeScript en la carpeta `front`, con tema oscuro, tema claro, menú adaptable y el Agente 05 de Alexander Sabogal.
- Centro de gestión documental con veintiuna herramientas locales de PDF y Office. Los iconos usan colores distintos para facilitar su identificación.
- Consolidador local de evidencias de entrega de equipos para Victoria, con Excel, fotos y planillas PDF. Consulta [la guía de evidencias](docs/evidencias-victoria.md).
- El Agente 05 ofrece búsqueda documental, consulta de fuentes, simulación orientativa y Academia SIAC. Los agentes 01 a 04 fueron retirados.
- Credenciales locales en `backend/.env`: el usuario y contraseña iniciales solicitados están configurados en este equipo. La contraseña se guarda como hash PBKDF2, no en el código ni en Git.

## Iniciar en Windows PowerShell

Se necesitan Python 3.11 o posterior, Node.js 20 o posterior y acceso a los registros de paquetes para la primera instalación.

**Terminal 1 — backend**

```powershell
cd 'C:\PROYECTOS ALEXANDER\SIGMA\backend'
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — frontend**

```powershell
cd 'C:\PROYECTOS ALEXANDER\SIGMA\front'
npm install
npm run dev
```

Para abrir la aplicación, escribe exactamente `http://127.0.0.1:5173/` en el navegador. Inicia sesión con tu cédula y la contraseña acordada. La documentación de la API está en `http://127.0.0.1:8000/docs`; abrir `http://127.0.0.1:8000/` también te llevará allí. No agregues asteriscos al final de ninguna dirección. El mensaje de ingreso será **«Alexander Sabogal ingresó»**.

Si trasladas el proyecto a otro equipo, `backend/.env` no se copia por seguridad. Genera allí un archivo nuevo a partir de `backend/.env.example`, con `SIGMA_USERNAME`, un hash `SIGMA_PASSWORD_HASH` y un secreto aleatorio `SIGMA_SESSION_SECRET`. Para generar los valores desde `backend`:

```powershell
python -c "from app.security.auth import hash_password; import getpass; print(hash_password(getpass.getpass('Nueva contraseña: ')))"
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Verificaciones

```powershell
cd 'C:\PROYECTOS ALEXANDER\SIGMA\backend'
python -m pytest -q
python -m ruff check app tests

cd 'C:\PROYECTOS ALEXANDER\SIGMA\front'
npm run build
```

## Arquitectura

```text
SIGMA/
├── backend/             FastAPI, reglas, autenticación y pruebas
├── front/               React + Vite + TypeScript
├── knowledge/public/    Procedimiento público de referencia
├── docs/                Decisiones y límites de esta versión
└── .gitignore           Excluye secretos, dependencias y cargas
```

Los endpoints bajo `/api/v1/agents` y el dashboard requieren token de la sesión. La sesión dura ocho horas y se guarda solo en `sessionStorage`; cerrar sesión la elimina. CORS admite únicamente el frontend local. La API escucha en `127.0.0.1` con los comandos anteriores.

## Herramientas PDF

### Conversiones Office

Las librerías `python-docx`, `openpyxl`, `python-pptx` y `pdfplumber` se instalan en `backend/.venv`. **PDF a Word** extrae texto seleccionable a DOCX editable; **PDF a Excel** exporta tablas detectables a hojas XLSX; **PDF a PowerPoint** crea una diapositiva visual por página (máximo 40). Los documentos escaneados requieren OCR, aún no integrado. Los objetos de la presentación visual no son editables individualmente.

**Word, Excel y PowerPoint a PDF** usan LibreOffice local. Si tienes una copia portátil dentro de `C:\PROYECTOS ALEXANDER\SIGMA\tools\LibreOffice`, configura `LIBREOFFICE_PATH` en `backend/.env` con la ruta completa de `soffice.exe` y reinicia el backend. `GET /api/v1/pdf/capabilities` informa qué herramientas están disponibles. Las conversiones usan carpetas temporales independientes y eliminan esos archivos al terminar.

Para actualizar las dependencias internas: `cd 'C:\PROYECTOS ALEXANDER\SIGMA\backend'; .\.venv\Scripts\python.exe -m pip install -r requirements.txt`. No se requiere instalación global de paquetes Python.

En el menú lateral, abre **Herramientas PDF**. Los archivos se envían únicamente al backend local, se procesan en memoria y se devuelven como descarga. Cada archivo admite hasta 25 MB, el total por operación hasta 100 MB y un PDF hasta 200 páginas. La conversión de PDF a PNG o JPG admite hasta 40 páginas por operación. Las contraseñas se usan durante la solicitud y no se guardan.

La API utiliza `POST /api/v1/pdf/{operacion}` con formulario multipart y token de sesión. Las operaciones previas siguen disponibles. Para extraer o eliminar, `pages` acepta rangos como `1-3,5`; para ordenar debe indicar todas las páginas una sola vez, como `3,1,2`. `degrees` acepta 90, 180 o 270. `watermark` recibe el texto de la marca. Optimizar conserva el archivo original cuando la compresión no reduce su tamaño. La extracción de texto no aplica OCR: los PDF escaneados pueden generar un TXT vacío.

**Firmar PDF** permite dibujar una firma o cargar una imagen PNG, JPG o WebP de hasta 5 MB. Selecciona la página, una de cuatro esquinas y el ancho de la firma entre 25 y 100 mm; el resultado se descarga como `pdf-firmado-visualmente.pdf`. La firma es una marca visual y no equivale a una firma digital con certificado. La API usa el campo multipart `signature` y los parámetros `page_number`, `position` y `signature_width`.

## Fuentes y reglas

El Agente 05 utiliza `matrix.pdf`, `entidad.pdf` y `tips.pdf` como fuentes documentales versionadas en PostgreSQL. Cada registro conserva documento y página. Las orientaciones son de apoyo y requieren validación humana. Consulta [la guía del Agente 05](docs/agente-05.md).

## Limitaciones y siguientes pasos

- El panel general contiene indicadores ficticios. El Agente 05 usa PostgreSQL en Neon cuando `DATABASE_URL` está configurada.
- El Agente 05 busca registros extraídos de los PDF, pero todavía requiere validación humana de su contenido. No ejecuta asignaciones oficiales ni utiliza IA externa.
- El Agente 05 tiene control de edición y auditoría de cambios. El restablecimiento de contraseña aún no está implementado.
- Antes de usar datos reales o abrir el servicio a una red, hace falta una revisión de seguridad, privacidad y reglas institucionales.

Consulta [docs/arquitectura.md](docs/arquitectura.md) para el mapa de componentes.
