# Contribuir

- Commit con la identidad del repo: `Felipe Gonzalez <45769917+fgvilches@users.noreply.github.com>`.
- Commits en inglés, imperativo y prefijo (`Add`, `Fix`, `Docs`, `Test`).
- Todo cambio de lógica lleva test en `tests/`; el test debe pasar tanto desde el checkout
  como desde `~/.hermes/plugins/model-providers/antigravity/tests/`.
- `__init__.py` es el corazón del plugin: ningún fix de cuota ni de selección de modelo se
  mergea sin cubrirlo en `test_antigravity.py`.
- Antes de abrir un PR: `./scripts/verify.sh` y `hermes plugins validate .`.
- Nunca commitear `.env`, `auth.json`, tokens, `__pycache__/` ni `.pyc`.
