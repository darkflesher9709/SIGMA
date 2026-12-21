# Consolidador de evidencias de entrega de equipos

El módulo aparece en **Panel general** y en **Usuarios SIAC → Victoria · Entrega de equipos** para el administrador y los identificadores incluidos en `SIAC_EVIDENCE_ALLOWED_USERS`. La API comprueba el permiso en todas las operaciones, incluidas las vistas previas y las descargas. Victoria todavía no tiene cuenta: cuando se conozca su identificador, un administrador podrá crearla con el procedimiento habitual y agregar el identificador a la variable, sin guardar contraseñas en el código.

## Activación local

En `backend/.env`:

```dotenv
SIAC_EVIDENCE_ENABLED=true
SIAC_EVIDENCE_ALLOWED_USERS=
SIAC_EVIDENCE_MAX_FILE_MB=25
SIAC_EVIDENCE_MAX_BATCH_MB=250
SIAC_EVIDENCE_TTL_HOURS=24
```

El administrador definido por `SIAC_KNOWLEDGE_ADMIN_USERNAME` o `SIGMA_USERNAME` tiene acceso. Para Victoria, agrega **su identificador de inicio de sesión**, no su nombre visible, a `SIAC_EVIDENCE_ALLOWED_USERS`; varios identificadores se separan con comas. Reinicia el backend tras cambiar `.env`. La función está desactivada por defecto para evitar enviar evidencias a un alojamiento externo por accidente. La configuración local de este equipo ya está activada.

Inicia el backend y frontend con los comandos del [README](../README.md). Carga un Excel XLSX, después fotos JPG/JPEG/PNG/WEBP y planillas PDF. La aplicación detecta hoja y columnas; el botón de selección manual permite corregirlas. Las filas vacías se ignoran. La asociación automática exige ítem exacto y punto normalizado; la placa se obtiene del Excel y aparece en cada página exportada. Los archivos sin pareja se muestran aparte para reasignarlos o retirarlos. Si hay ítems repetidos o sin número en el Excel, corrige el inventario antes de asociar esas evidencias: no se puede determinar su placa sin ambigüedad. Abre **Ver** para revisar cada imagen o página, ajustar el giro y el orden. Si el giro de un escaneo es incierto, confírmalo en la vista previa. La aplicación selecciona automáticamente todos los puntos completos a medida que cargas archivos; puedes cambiar la selección manualmente o pulsar **Seleccionar todos los completos**. Antes de unificar, revisa cuántos procesos se incluirán y cuáles siguen pendientes. Cada proceso queda agrupado en páginas horizontales con ítem, placa, punto y tipo de evidencia. La barra muestra el avance de generación por páginas. Cuando llegue al 100 %, usa **Descargar PDF** o **Descargar Word**. Si cambias archivos, asociaciones, orientación, orden o selección, vuelve a unificar antes de descargar. **Restablecer proceso** retira los originales almacenados temporalmente en el servidor; las exportaciones se generan en memoria y se descargan al navegador. Los lotes vencen tras 24 horas por defecto.

## Muestra de Usaquén

Las copias anonimizadas y los resultados de ejemplo están en `backend/private/evidence_demo/`, excluido de Git. La muestra conserva el ítem **2**, la placa **2250588** y el punto **USAQUEN** del Excel. La foto adjunta real es **JPEG**, aunque el prompt decía WEBP; ambos formatos están admitidos. El PDF original estaba girado; la copia de prueba se revisó horizontal con el encabezado arriba. Se ocultaron la persona de la fotografía y los campos con datos personales de la planilla. El PDF de muestra tiene dos páginas: foto con datos del punto y planilla. El DOCX contiene texto editable para ítem, placa y punto, además de dos imágenes incrustadas. Se abrió con Word local, se renderizó y se comprobó que ocupa dos páginas, con la planilla horizontal y sin páginas en blanco. Las imágenes incrustadas se pueden mover o sustituir en Word; el contenido escaneado no se vuelve texto editable.

No subas los originales ni los resultados a GitHub o Neon. En la versión local los lotes se guardan temporalmente en `backend/private/evidence_batches/`. En FastAPI Cloud se usa la carpeta temporal `/tmp/siac_evidence_batches`: los archivos se envían al servidor para procesarlos y pueden desaparecer al reiniciar, escalar a cero o redesplegar. Descarga los resultados en la misma sesión; no trates el lote como almacenamiento permanente.
