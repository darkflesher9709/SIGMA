# Agente 05 — Centro de Conocimiento Inteligente

El Agente 05 usa la base PostgreSQL existente. Al importar `matrix.pdf`, `entidad.pdf` y `tips.pdf`, conserva el original en PostgreSQL, crea una versión por SHA-256 y extrae filas de tablas. Las páginas vacías se omiten. Cada registro conserva documento y página. Ninguna fila se marca automáticamente como validada.

En la versión de `entidad.pdf` revisada para esta entrega, dos entidades aparecen fuera de los bordes de la tabla; sus textos se transcribieron con página de origen y se agregan solo cuando el SHA-256 coincide con esa versión. Una versión distinta requiere revisar esas dos entradas antes de incorporarlas.

## Uso

1. Inicia sesión con la cuenta administradora y entra en **Alexander Sabogal → Agente 05 → Conocimiento**.
2. En **Biblioteca**, importa los tres PDF. Si vuelves a importar exactamente el mismo archivo, la versión no se duplica.
3. Consulta **Dependencias**, **Entidades** y **Tips y reglas**. Abre una fila para ver sus detalles y la página original. Las columnas de confusión y exclusión de la matriz se muestran separadas.
4. Usa la búsqueda para localizar términos con o sin tilde. El simulador muestra alternativas y preguntas de verificación, sin asignar ni cerrar peticiones.
5. En **Academia**, responde preguntas basadas en las fuentes; los intentos y el progreso se guardan por usuario.

## Si aparece «El Agente 05 requiere PostgreSQL» en localhost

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
- La Academia incluye una primera batería de cuatro preguntas con fuente. El historial se guarda, pero la repetición espaciada aún no está implementada.
- Las páginas vacías de los tres PDF se excluyen de la indexación. Los originales conservan todas sus páginas.
