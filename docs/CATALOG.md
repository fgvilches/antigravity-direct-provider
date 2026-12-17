# Publicar en el catálogo de Hermes

Convención oficial (resumen de la guía *Submitting to the Plugin Catalog*):

1. Repo **público** y clonable por HTTPS.
2. `plugin.yaml` + al menos un entrypoint: `__init__.py` (este plugin es
   `kind: model-provider`, así que el entrypoint es solo `__init__.py` — no hay
   `desktop/` ni `dashboard/`).
3. Validar exactamente el commit que se va a fijar:

   ```sh
   hermes plugins validate . --install-deps
   ```

4. PR a `NousResearch/hermes-agent` agregando **un** archivo
   `plugin-catalog/antigravity-direct-provider.yaml` con `repo`, `sha` de 40 caracteres,
   `version` entre comillas, `category: models`, `maintainer` y `capabilities`.
5. El CI clona el SHA fijado y corre el validador; un maintainer revisa y mergea.
6. Actualizar = nuevo PR que cambia el SHA (nunca self-updating code).

Reglas que ya respeta este plugin: el binario `agy` se declara como
`external_dependencies` y **no se distribuye** con el plugin, sin parcheos de core, sin
`eval`, superficies públicas únicamente (`ACPClient`, `providers.register_provider`),
credenciales solo vía `agy login` (el plugin no declara `requires_env` ni `optional_env`
porque no maneja secretos), sin telemetría propia.

## Estado actual

El repo público es https://github.com/fgvilches/antigravity-direct-provider. Entry del
catálogo en `docs/catalog-entry.yaml` — **borrador**: `sha: PENDING-FILL-LATER`, se
completa con el SHA del commit publicado después del push (la regla pide el SHA exacto
del commit pineado, nunca `main`).

- 1.0.0: pendiente — PR de alta en `NousResearch/hermes-agent`
  (`plugin-catalog/antigravity-direct-provider.yaml`) con el SHA fijado.

Pendiente para una submission prolija: descripción bilingüe, `known_issues` completos y
un `sha` real (hoy `PENDING-FILL-LATER`).

Referencias:
- https://hermes-agent.nousresearch.com/docs/developer-guide/plugins/catalog-submission
- https://hermes-agent.nousresearch.com/docs/developer-guide/plugins
