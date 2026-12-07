# Demostración pública en GitHub Pages

La interfaz está en `front`. `npm run build:pages` compila con Vite en `front/dist`, usando la ruta base `/SIGMA/`. La publicación automática está en `.github/workflows/pages.yml` y se ejecuta al subir cambios a `main`.

GitHub Pages solo aloja archivos estáticos. Esta versión pública permite recorrer la interfaz y el panel con datos ficticios. El login real, los cinco agentes, las herramientas PDF y las conversiones Office requieren el backend FastAPI y no están habilitados en Pages. No subas documentos reales para probar la demostración.

## Primera publicación

1. En GitHub, crea un repositorio público y vacío llamado `SIGMA`. Si ya tienes `darkflesher9709/SIGMA` privado, abre **Settings → General → Danger Zone → Change repository visibility → Public**. Confirma que quieres mostrar el código a cualquiera.
2. Desde PowerShell, entra en `C:\PROYECTOS ALEXANDER\SIGMA`. Si el repositorio aún no tiene remoto, ejecuta `git remote add origin https://github.com/darkflesher9709/SIGMA.git`. En este proyecto `origin` ya está configurado: verifica con `git remote -v`.
3. Publica los cambios con `git switch main`, `git add .`, `git commit -m "Publicar demostración en Pages"` y `git push origin main`.
4. En GitHub abre **Settings → Pages**. En **Build and deployment → Source** selecciona **GitHub Actions**.
5. Abre la pestaña **Actions** y el flujo **Publicar demostración en GitHub Pages**. Cuando termine correctamente, el enlace estará en **Settings → Pages**: `https://darkflesher9709.github.io/SIGMA/`.

## Cambios futuros

Después de editar el proyecto: `git switch main`, `git add .`, `git commit -m "Describir el cambio"`, `git push origin main`. El flujo volverá a compilar y publicar `front/dist`.

Para comprobar la compilación localmente: entra en `front` y ejecuta `npm ci` y `npm run build:pages`. Abre `front/dist/index.html` como texto para verificar que los recursos empiezan por `/SIGMA/assets/`. La compilación local normal continúa con `npm run build` y ruta base `/`.
