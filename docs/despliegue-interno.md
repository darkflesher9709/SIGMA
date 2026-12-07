# SIGMA AI en la red del trabajo

El repositorio GitHub guarda el código. La dirección que compartirán los compañeros la entrega el **servidor interno**; GitHub por sí solo no ejecuta el backend FastAPI ni las conversiones PDF.

## Publicar el código

Crear un repositorio **privado** en GitHub y vincularlo desde esta carpeta:

```powershell
cd 'C:\PROYECTOS ALEXANDER\SIGMA'
git remote add origin https://github.com/ORGANIZACION/SIGMA.git
git push -u origin feature/sigma-office-conversions
```

No subir `backend/.env`, `backend/users.json`, documentos de trabajo, `backend/.venv`, `front/node_modules` ni `front/dist`. `.gitignore` excluye estos archivos y carpetas. El procedimiento en `knowledge/public` es una referencia pública del proyecto.

## Preparar el servidor

Instalar Python 3.11+, Node.js 20+ y las herramientas locales que utilice el proyecto. El servidor debe poder resolver una dirección interna estable. Configurar HTTPS en el proxy interno aprobado por la organización antes de compartir credenciales.

```powershell
cd 'C:\RUTA\SIGMA\backend'
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Editar `backend/.env` en el servidor: establecer `SIGMA_SESSION_SECRET` aleatorio, `SIGMA_SERVE_FRONTEND=true` y `SIGMA_USERS_FILE=users.json`. Configurar `SIGMA_USERNAME` y `SIGMA_PASSWORD_HASH` para la cuenta de Alexander, o crear cuentas individuales con el comando siguiente. Mantener `.env` y `users.json` fuera de Git.

```powershell
cd 'C:\RUTA\SIGMA\backend'
.\.venv\Scripts\python.exe add_user.py colega-123 'Nombre del compañero'
```

La contraseña se solicita sin mostrarla y se guarda como hash. Cada compañero debe usar su propia cuenta.

```powershell
cd 'C:\RUTA\SIGMA\front'
npm ci
npm run build

cd 'C:\RUTA\SIGMA\backend'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

El proxy interno debe enviar las peticiones del sitio a `127.0.0.1:8000`. El backend sirve el frontend compilado desde `front/dist` y la API bajo `/api/v1` en el mismo origen. Si el proxy y el backend están en equipos diferentes, ajustar la dirección de escucha a la interfaz privada y restringirla con el firewall del servidor.

Si la organización aloja el frontend en otro origen, establecer `VITE_API_BASE_URL` antes de `npm run build` y agregar exactamente ese origen a `SIGMA_CORS_ORIGINS` en `backend/.env`.

Para verificar el servidor: abrir `/api/v1/health`, luego la dirección raíz del sitio y probar una cuenta individual. Las herramientas Word/Excel/PowerPoint a PDF requieren LibreOffice local y `LIBREOFFICE_PATH` en `backend/.env`.

La plataforma sigue siendo una demostración independiente y no está conectada a sistemas institucionales. No utilizar documentos confidenciales hasta que la organización apruebe el servidor, acceso y tratamiento de datos.
