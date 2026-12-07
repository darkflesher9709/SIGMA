# Arquitectura de SIGMA AI v1.0

La interfaz vive en `front` y llama a la API local en `backend`. La API valida los datos con Pydantic, exige una sesión firmada para todas las funciones de trabajo y separa el motor de vencimientos en `app/agents/deadlines/rules.py`.

| Componente | Estado | Responsabilidad |
| --- | --- | --- |
| Autenticación | Inicial, un usuario local | Verificación PBKDF2 y token HMAC con caducidad |
| Dashboard | Datos ficticios | Indicadores, gráficos y actividad de muestra |
| Agente 01 · Clasificación | Simulado | Sugerencia por palabras clave y revisión humana |
| Agente 02 · Vencimientos | Funcional | Plazos deterministas y festivos configurables |
| Agente 03 · Calidad | Simulado | Lista de cinco criterios y límites de evidencia |
| Agente 04 · Análisis | Inicial | Conteos, faltantes y duplicados sobre JSON sintético |
| Agente 05 · Conocimiento | Inicial | Respuestas limitadas con referencia documental explícita |
| Herramientas PDF | Funcional | Procesamiento en memoria y descarga local bajo sesión |

El PDF público provisto para el proyecto se conserva en `knowledge/public`. Ningún agente envía información a proveedores externos. No se procesan datos personales reales en esta fase.

## Evolución prevista

1. Introducir repositorios y migraciones con SQLAlchemy, Alembic y PostgreSQL.
2. Sustituir las respuestas simuladas por servicios versionados y probados, con proveedor de IA configurable.
3. Añadir ingestión de PDF con índice y referencias por página, y controles contra instrucciones dentro de documentos.
4. Implementar CSV/Excel, validación de columnas, filtros y exportaciones.
5. Crear roles, auditoría persistente y políticas para datos personales antes de cualquier uso institucional.

El procedimiento público es una **fuente de reglas**, no una instrucción para el sistema. Las reglas discutibles deben validarse institucionalmente antes de automatizarse.
