# Setup

Guía corta para instalar el plugin en un Hermes local.

## 1. requisitos

- Hermes >= 0.21 (el `ACPClient` público con el que habla el plugin).
- La **Antigravity CLI** (`agy`) en `PATH`: <https://antigravity.google/cli>. No se
  distribuye con el plugin; cada usuario la instala por su cuenta.
- Una suscripción Antigravity activa: el plugin consume la suscripción del usuario a
  través de su propio CLI.

## 2. instalar

```sh
cd ~/Desktop/code/antigravity-direct-provider
./scripts/install.sh
```

El script copia:

- `plugin.yaml`, `__init__.py` y `README.md` → `~/.hermes/plugins/model-providers/antigravity/`
- `tests/*.py` → `~/.hermes/plugins/model-providers/antigravity/tests/`

y habilita el plugin con `hermes plugins enable antigravity`.

## 3. iniciar sesión

```sh
agy login          # el flujo OAuth de Google del propio CLI
```

`hermes model` y la tarjeta Accounts del Desktop también ofrecen **Sign in** (el perfil
declara `login_args = ("login",)`), y `missing_credentials_hint()` apunta al mismo
comando. El plugin nunca toca el token: vive dentro de `agy`.

## 4. usarlo

```sh
hermes --provider antigravity -m claude-sonnet-5-5-high
hermes --provider antigravity -m gemini-4-carbon-medium -p "di hola"
```

En una sesión: `/model antigravity` y elegir fila. Los alias del perfil también
resuelven: `/model neon`, `/model carbon`, `/model hydrogen`, `/model sonnet`,
`/model opus`, `/model antigravity-default`.

La cuota de la suscripción se reporta sola vía `fetch_account_usage`
(`agy usage`): ventanas semanales y de cinco horas por familia de modelo.

| Env var | Default | Purpose |
|---|---|---|
| `ANTIGRAVITY_COMMAND` | `agy` | Path to the binary (also `AGY_CLI_PATH`, `ANTIGRAVITY_CLI_PATH`) |
| `ANTIGRAVITY_ARGS` | `acp` | Argv tail for inference |
| `ANTIGRAVITY_CONTEXT_LENGTH` | `1000000` | Declared context window |

## 5. verificar

```sh
./scripts/verify.sh
hermes plugins list | grep -w antigravity
hermes plugins doctor ~/.hermes/plugins/model-providers/antigravity
hermes auth status antigravity
```

## actualizar el plugin (importante)

El perfil de proveedor se importa al arrancar: copiar un `__init__.py` nuevo **no**
surte efecto hasta reiniciar. Opciones:

1. Volver a correr `./scripts/install.sh`, y
2. reiniciar el gateway (`hermes gateway restart`) o abrir una sesión nueva.

## desinstalar

```sh
hermes plugins disable antigravity
rm -rf ~/.hermes/plugins/model-providers/antigravity
```
