# TODO

- [ ] PR al catálogo con SHA fijo, descripción bilingüe y `known_issues` completos.
- [ ] CI con `hermes plugins validate` sobre el commit pineado (el runner necesita el
      árbol de hermes-agent y el CLI `hermes`).
- [ ] Vision: enviar partes de imagen en el `prompt` ACP cuando `ACPClient` lo permita
      (hoy el puente es solo texto y el perfil declara `supports_vision: False`).
- [ ] Tool calls nativas por ACP en vez del puente de prompt, si Hermes expone la API.
- [ ] Parsear también el gem JSON de `agy usage` (`remaining_fraction`) como respaldo del TSV.
- [ ] Health check: `supports_health_check` solo si agy expone un probe ACP/HTTP utilizable.
- [ ] Invalidar la caché de 5 min de `agy models` / `agy usage` al cambiar de login.
