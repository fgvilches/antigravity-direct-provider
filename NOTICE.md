# NOTICE

Este plugin es **código original** (`__init__.py`, parsers, perfil de proveedor, tests y
documentación): no deriva de `antigravity-agy`, `antigravity-acp-provider` ni de ningún
otro plugin de Antigravity, y no copia código de ellos.

- **`agy` no se distribuye con el plugin.** `agy` es el CLI oficial de Google
  (https://antigravity.google/cli) y se declara en `plugin.yaml` como
  `external_dependencies: [command: agy]`: cada usuario lo instala por su cuenta y el
  plugin solo lo invoca desde el `PATH` (o la ruta que indiquen `ANTIGRAVITY_COMMAND` /
  `AGY_CLI_PATH` / `ANTIGRAVITY_CLI_PATH`).
- **El plugin nunca lee ni almacena archivos de credenciales.** No abre `.env`,
  `auth.json`, el login de `agy`, ni ningún store de credenciales; el inicio de sesión
  pertenece a `agy login` y el token nunca pasa por el plugin. El plugin solo consume la
  suscripción Antigravity del usuario a través de su propio CLI.
