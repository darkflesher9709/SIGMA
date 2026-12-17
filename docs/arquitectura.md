# Arquitectura de SIAC IA

La interfaz React y TypeScript está en `front` y usa la API FastAPI de `backend`. La versión publicada sirve ambas desde la misma dirección HTTPS. La autenticación usa hash PBKDF2, tokens HMAC y cuentas guardadas en PostgreSQL. Las variables de conexión y sesión permanecen fuera de Git.

| Componente | Estado | Responsabilidad |
| --- | --- | --- |
| Panel general | Demostración | Indicadores y gráficos con datos ficticios |
| Alexander Sabogal · Agente 05 | Operativo con validación humana | Directorio documental, búsqueda, reglas orientativas, academia y fuentes |
| Herramientas PDF | Operativo | Procesamiento y descarga bajo sesión; algunas conversiones Office requieren LibreOffice |
| Camilo, Vayolet y Andrés | Espacios vacíos | Pendientes de definición de tareas y permisos |

El Agente 05 extrae filas de los PDF autorizados y conserva versiones y originales en PostgreSQL. El acceso a los originales, la importación y la edición requieren la cuenta administradora; las ediciones generan historial. Los documentos no se incluyen en GitHub. Consulta [Agente 05](agente-05.md) para el flujo y sus límites.

Las antiguas páginas y rutas API de los agentes 01 a 04 se retiraron por solicitud del usuario. Su historial sigue disponible en Git.
