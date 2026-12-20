# Agente 05 — Dependencias y Entidades · Centro de Conocimiento SIAC IA

El Agente 05 usa la base PostgreSQL existente. Acepta `DEPENDENCIAS Y ENTIDADES.pdf` (o el nombre anterior `matrix.pdf`), `entidad.pdf` y `tips.pdf`. La nueva matriz ocupa la misma fuente lógica `matrix.pdf`: la versión anterior permanece en el historial, mientras que la nueva es la única activa. Cada versión conserva el original, su SHA-256, nombre y fecha. Las páginas vacías se omiten de los registros. Ninguna fila se marca automáticamente como validada.

En la versión de `entidad.pdf` revisada para esta entrega, dos entidades aparecen fuera de los bordes de la tabla; sus textos se transcribieron con página de origen y se agregan solo cuando el SHA-256 coincide con esa versión. Una versión distinta requiere revisar esas dos entradas antes de incorporarlas.

## Uso

1. Inicia sesión y entra en **Alexander Sabogal → Agente 05 → Conocimiento** o **Vayolet Rodríguez → Agente 05 → Conocimiento**. Ambos accesos abren el mismo centro y los mismos documentos; favoritos e historial de aprendizaje pertenecen a cada cuenta.
2. En **Dependencias**, usa las tarjetas, filtros, búsqueda, mapa visual, comparador y advertencias. La ficha presenta servicios, confusiones, exclusiones y notas por separado. Una celda vacía muestra «Información pendiente de validación».
3. En **Biblioteca**, la cuenta administradora puede importar una versión nueva. Reimportar el mismo archivo no duplica la versión. También puede consultar los originales; otros usuarios solo ven los registros estructurados.
4. El **Simulador** muestra reglas documentadas y coincidencias textuales con fuente, preguntas por resolver y revisión humana obligatoria. No asigna ni cierra peticiones.
5. En **Academia**, las tarjetas de memoria y preguntas registran progreso real por usuario. Las tarjetas acertadas vuelven a estar pendientes en intervalos crecientes; las no recordadas reaparecen después de una hora.

## Si aparece «El Agente 05 requiere PostgreSQL» en localhost

La consulta local del Agente 05 ahora lee automáticamente `C:\Users\Usuario\Downloads\DEPENDENCIAS Y ENTIDADES.pdf` cuando no hay `DATABASE_URL`. Si están en Descargas, también lee `entidad.pdf` y `tips.pdf`. No copia esos archivos al repositorio. Favoritos, respuestas y tarjetas de memoria se guardan en `backend/.local-knowledge.sqlite3`, excluido de Git. La versión publicada continúa usando Neon. Al abrir Conocimiento se muestra directamente el directorio y su ficha; la pestaña Inicio conserva el resumen general.

Si el PDF cambia de carpeta, vuelve a colocarlo en Descargas. Para consultar la misma base de Neon desde localhost, configura `DATABASE_URL` como se indica a continuación.

La versión local necesita su propia `DATABASE_URL`. La conexión configurada en FastAPI Cloud no se copia automáticamente al equipo. Ejecuta en PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File 'C:\PROYECTOS ALEXANDER\SIGMA\scripts\configure-local-knowledge.ps1'
```

Pega la **Connection String** completa desde Neon cuando se solicite; no la compartas en el chat. El script comprueba la conexión con validación TLS antes de guardar la URL en `backend/.env`, que está excluido de Git. Reinicia el backend y actualiza la página local. Si solo necesitas usar la plataforma publicada, entra directamente en `https://sigma-ai.fastapicloud.dev/`.

La persona administradora se define con `SIAC_KNOWLEDGE_ADMIN_USERNAME`. Solo esa cuenta puede importar, abrir originales, editar o cambiar estados. Otros usuarios autenticados pueden consultar registros, practicar y guardar favoritos. Las ediciones se registran con autor, estado previo y nuevo. La autenticación de las rutas usa la sesión existente.

Los originales **no deben añadirse al repositorio**. La carpeta temporal `backend/app/knowledge_seed/` está ignorada por Git y permite la importación inicial al desplegar. Después de verificar la importación en Neon, elimina las copias temporales de esa carpeta; los originales permanecen en la base de datos y accesibles solo desde la ruta protegida.

## Límites actuales

- Los documentos son una referencia de trabajo; su vigencia y las competencias requieren validación humana. La nota de Inspección y Vigilancia se muestra como **no vigente según la fuente**, sin afirmación de validación oficial.
- La búsqueda usa coincidencias normalizadas de texto y siglas conocidas. No ejecuta clasificación semántica ni IA externa.
- Los PDF contienen filas extensas: cada fila se conserva como un registro con texto de servicios, confusiones y exclusiones. Aún no hay una taxonomía validada de cada servicio individual.
- El simulador cubre situaciones documentadas específicas. Para otros casos devuelve evidencia insuficiente y pide revisión humana.
- La Academia incluye una primera batería de seis preguntas con fuente y tarjetas de memoria basadas en cada dependencia. Las tarjetas requieren que el usuario evalúe honestamente si recordó el contenido; no son una prueba automática.
- El mapa agrupa por el tipo de nombre de la dependencia; permite ampliar, desplazar, desplegar un resumen de servicios y abrir fichas. Es una ayuda de navegación, no un organigrama ni una relación oficial de competencias.
- Las páginas vacías de los tres PDF se excluyen de la indexación. Los originales conservan todas sus páginas.
