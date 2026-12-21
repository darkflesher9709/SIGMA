# SIGMA AI en FastAPI Cloud y Neon

Esta guía prepara una demostración con datos ficticios. El backend y el frontend comparten un dominio HTTPS de FastAPI Cloud; PostgreSQL de Neon guarda cuentas adicionales. El consolidador de evidencias puede procesar archivos temporales en el servidor, sin guardarlos en Neon.

## Planes gratuitos verificados el 7 de diciembre de 2026

- FastAPI Cloud Hobby: sin tarjeta, hasta 3 aplicaciones, Nano de 0,1 CPU y 500 MiB, 180 horas de réplica por periodo, 5 GB de salida y 500 minutos de compilación. Escala a cero cuando no hay uso; el primer acceso tras inactividad puede tardar. Fuente: https://fastapicloud.com/pricing/
- Neon Free: sin tarjeta, hasta 100 proyectos, 100 CU-horas al mes y 1 GB por proyecto. El cómputo escala a cero tras 5 minutos sin actividad y vuelve al recibir consultas. Fuente: https://neon.com/pricing

Los planes y cuotas pueden cambiar. No seleccionar opciones de pago ni introducir tarjeta.

## Preparación local

Desde la raíz del proyecto en PowerShell:

```powershell
& '.\scripts\prepare-cloud.ps1'
```

El script compila `front` para la ruta `/` y copia el resultado a `backend/app/static`. Esa carpeta se omite en Git, pero `backend/.fastapicloudignore` y la configuración de empaquetado la incluyen en FastAPI Cloud. La CLI oficial lee `backend/pyproject.toml` y usa Python 3.13.

## Cuentas y secretos

1. Crear o reutilizar un proyecto **Free** en Neon. Copiar su cadena de conexión desde el panel de Neon. No pegarla en Git ni en el chat.
2. Crear o reutilizar una aplicación **Hobby** en FastAPI Cloud. La aplicación no se conecta a sistemas institucionales.
3. Ejecutar `scripts/configure-cloud.ps1` en tu propia PowerShell. El script pide la conexión de Neon sin mostrarla, crea una cuenta de prueba con contraseña nueva de al menos 12 caracteres, guarda `DATABASE_URL` y `SIGMA_SESSION_SECRET` como secretos del servidor, y activa `SIGMA_SERVE_FRONTEND=true`. No reutilizar la contraseña personal compartida anteriormente.
4. Para añadir cuentas independientes después, ejecutar `powershell -ExecutionPolicy Bypass -File '.\scripts\configure-cloud.ps1' -AddUserOnly` desde la raíz del proyecto. Pedirá la cadena de Neon sin mostrarla y una contraseña nueva, sin cambiar las variables del servidor ni reiniciarlo. No compartir una sola cuenta entre compañeros.

La conexión PostgreSQL fuerza `sslmode=verify-full` y usa el paquete de certificados CA de `certifi`: verifica la cadena de certificados y el nombre del host. La migración `CREATE TABLE IF NOT EXISTS sigma_users` se ejecuta al iniciar la aplicación y se puede repetir sin borrar datos.

## Despliegue

En PowerShell, tras instalar dependencias de `backend` y autenticarte mediante el navegador cuando la CLI lo pida:

```powershell
cd 'C:\PROYECTOS ALEXANDER\SIGMA\backend'
.\.venv\Scripts\fastapi.exe cloud login
.\.venv\Scripts\fastapi.exe cloud deploy
```

La CLI debe reutilizar la aplicación vinculada en `.fastapicloud` en los despliegues siguientes. Si propone un plan con cobro o exige tarjeta, detener ese paso.

El consolidador usa `SIAC_EVIDENCE_ENABLED=true` y `SIAC_EVIDENCE_STORAGE_DIR=/tmp/siac_evidence_batches` en FastAPI Cloud, con límites de 10 MB por archivo y 50 MB por lote. Los lotes en `/tmp` son temporales y pueden desaparecer al reiniciar, escalar a cero o redesplegar la aplicación; termina y descarga cada unificación en la misma sesión. No uses esta carpeta como archivo permanente.

Para generar un informe de visita, sube un formato Word `.docx` que contenga una tabla con los encabezados `Lugar`, `Fecha` y `Asistentes`. Los formatos antiguos `.doc` deben guardarse como `.docx` en Word antes de subirlos; el servidor no tiene Microsoft Word ni LibreOffice. Selecciona el punto con planilla PDF asociada, usa la lectura automática como apoyo y revisa los nombres escritos a mano, el lugar y la fecha contra la planilla original. Confirma la revisión antes de descargar. El informe conserva la plantilla, sustituye esos campos y adjunta imágenes de la planilla; revisa también cualquier texto fijo del formato que corresponda a otra visita. Ni el formato ni las planillas se guardan en Neon: permanecen en el lote temporal.

## Verificación

Abrir la URL HTTPS que devuelve la CLI, comprobar la interfaz, `/api/v1/health` y `/api/v1/health/database`. Iniciar sesión con una cuenta de prueba, cerrar sesión y repetir después de un reinicio para comprobar persistencia. Probar únicamente documentos sintéticos y pequeños: Nano tiene 500 MiB y las conversiones grandes pueden superar ese límite. Las conversiones Word/Excel/PowerPoint a PDF requieren LibreOffice, que no está instalado en FastAPI Cloud Hobby.
