# Changelog

## 1.0.0 — 2026-12-17

- **Lanzamiento público inicial** del plugin como repo independiente
  (`fgvilches/antigravity-direct-provider`): Google Antigravity como provider normal de
  Hermes sobre el CLI oficial `agy` — transporte `agy acp` sobre ACP con el `ACPClient`
  público de Hermes, modelos en vivo desde `agy models` con `FALLBACK_MODELS` curado,
  sign-in con `agy login` y contexto de 1M de tokens.
- **Cuota reportada**: `fetch_account_usage` corre `agy usage` y devuelve las ventanas
  semanales / de cinco horas por familia de modelo como `AccountUsageSnapshot`
  (scope `model`). Es el diferencial frente a `antigravity-agy` y
  `antigravity-acp-provider`, que no implementan `fetch_account_usage` y por lo tanto no
  reportan cuota a Hermes.
- **Fix: inversión de cuota.** `agy usage` reporta **limit remaining**
  (`Weekly Limit Remaining 99%`), y el parser guardaba esa cifra tal cual en
  `used_percent` — una cuota al 100 % restante se mostraba como 100 % usada y una al
  99 % como 99 % usada. `_parse_usage_rows` ahora convierte en el límite del parser:
  `used = 100 - remaining` (100 % → 0 %, 97 % → 3 %, 99 % → 1 %), con el detalle y el
  `reset_at` derivados del mismo TSV.
- Tests: 9 unitarios, sin red y sin credenciales; el bootstrap de paths busca el árbol
  `hermes-agent/` caminando hacia arriba desde el test (más `HERMES_HOME` y
  `$HOME/.hermes`) y carga el plugin desde la raíz del repo, así el mismo archivo pasa
  en el checkout y en `~/.hermes/plugins/model-providers/antigravity/tests/`.
