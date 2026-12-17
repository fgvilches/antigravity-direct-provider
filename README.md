# antigravity-direct-provider

A **normal inference provider** for Google Antigravity inside Hermes: the official `agy`
CLI driven over ACP, its live model catalog in the `/model` picker, and the plan's real
quota reported through Hermes' account-usage route.

![Antigravity Direct Provider](docs/screenshots/portada.png)

### New in this release

- **Initial public release (1.0.0)**: `agy acp` over ACP through Hermes' public
  `ACPClient`, live models from `agy models` with a curated fallback, sign-in via
  `agy login`, 1M context window, and quota from `agy usage`.
- **Quota actually reported**: `fetch_account_usage` returns the weekly / five-hour
  windows per model family — the `antigravity-agy` and `antigravity-acp-provider`
  plugins do not implement it, so they report no quota at all.
- **Quota inversion fixed**: agy reports `… Limit Remaining`, and the parser stored that
  figure as `used_percent`, so a fresh quota read as an exhausted one. `_parse_usage_rows`
  now stores `100 − remaining` at the parser's boundary (100 % → 0 % used).

## How it works

| Piece | Source |
|---|---|
| Transport | `agy acp` — the CLI's Agent Client Protocol stdio server, driven by Hermes' public `agent.acp_client.ACPClient` |
| Model list | `agy models` (cached 5 min) → `fetch_models()` / `discover_models()` / `list_models()`, plus `FALLBACK_MODELS` mirroring the same ids and order when the CLI cannot answer |
| Quota | `agy usage` → weekly / five-hour windows per model family, reported through `fetch_account_usage` (`AccountUsageSnapshot`, scope `model`) |
| Sign-in | `agy login` — the plugin never reads, copies or stores the token |
| Context window | 1M tokens, the window agy reports for every model (override: `ANTIGRAVITY_CONTEXT_LENGTH`) |

Each request opens one short-lived ACP session, selects the requested model, sends the
formatted conversation as a single prompt and collects the streamed chunks. Hermes'
toolset is forwarded as a prompt-level bridge; Antigravity's own permission requests are
answered `cancelled`, so nothing runs outside Hermes' approvals. The reasoning tier is
baked into the model id (`…-low`, `…-medium`, `…-high`, `…-xhigh`), so the profile
deliberately exposes no reasoning-effort control: the tier you pick is the tier agy runs.

## Differential: quota the other Antigravity providers do not report

| Plugin | Inference | Quota |
|---|---|---|
| `antigravity-agy` | `agy` | **no** — no `fetch_account_usage` |
| `antigravity-acp-provider` | ACP | **no** — no `fetch_account_usage` |
| **this plugin** | `agy acp` via Hermes' public `ACPClient` | **yes** — `agy usage` → `fetch_account_usage` |

Without `fetch_account_usage`, Hermes has no numbers to show for the provider: the
Desktop account card and every quota surface stay empty. This plugin implements it, so
the plan's weekly / five-hour windows per model family (`Gemini Models`,
`Claude and GPT models`) appear where Hermes renders account usage, each scoped `model`
— never to the whole login.

## Layout

```
plugin.yaml              # Hermes plugin manifest (kind: model-provider)
__init__.py              # provider profile, ACP client, agy models/usage parsers
docs/                    # catalog notes, setup, catalog entry (draft)
scripts/                 # install.sh / verify.sh
tests/                   # 9 tests, no network and no credentials
```

## Quick start

See [docs/SETUP.md](docs/SETUP.md). In short:

```sh
./scripts/install.sh          # → ~/.hermes/plugins/model-providers/antigravity/
agy login                     # the CLI's own Google OAuth flow (never read by the plugin)
hermes --provider antigravity -m claude-sonnet-5-5-high -p "hola"
```

Requires the Antigravity CLI on `PATH` (<https://antigravity.google/cli>) and an active
Antigravity subscription — the plugin consumes the user's own subscription through `agy`.

## Verify

```sh
./scripts/verify.sh                                       # tests (9) + `hermes plugins validate`
hermes plugins list | grep -w antigravity                 # enabled, 1.0.0, source: user
hermes plugins doctor ~/.hermes/plugins/model-providers/antigravity
hermes auth status antigravity                            # antigravity: logged in
```

The tests import Hermes' own `providers` / `agent` packages, so they run with the
interpreter inside Hermes' venv — a system `python3` older than 3.10 fails on
`hermes_constants`. `scripts/verify.sh` picks the right one; call it instead of a bare
`python tests/test_antigravity.py`.

## Disclosure

- **The plugin never reads credential files.** No `.env`, no `auth.json`, no other
  tool's login, no credential store: sign-in belongs to `agy login` and the token stays
  inside the CLI. The plugin only shells out to `agy` from `PATH` (or
  `ANTIGRAVITY_COMMAND` / `AGY_CLI_PATH` / `ANTIGRAVITY_CLI_PATH`).
- **It runs the user's own `agy` binary**; the CLI is not bundled with the plugin and
  nothing is downloaded by it.
- **It consumes the user's Antigravity subscription** (`agy models`, `agy usage`,
  `agy acp`), which is what the plan's limits are read from. No telemetry, no self-update,
  no writes outside Hermes' own state.

## Known issues

- **No vision.** `ACPClient._format_messages_as_prompt` renders text parts only, so an
  image attached to a message is dropped before it reaches agy. Both the profile
  `supports_vision` and every `model_capabilities[*].supports_vision` declare `False`, so
  Hermes does not route images here expecting pixels to arrive.
- **Tool calls are prompt-bridged, not ACP-native.** Hermes' toolset is rendered into the
  prompt and the agent answers with `<tool_call>` blocks in OpenAI shape; Antigravity's own
  permission requests are answered `cancelled`, so its native tools never run behind
  Hermes' back.
- **No health check** (`supports_health_check=False`): there is no HTTP `/models`
  endpoint to probe on `acp://antigravity`.
- **`agy models` / `agy usage` are cached 5 minutes**; a fresh `agy login` or a changed
  plan can take up to that long to show. Without `agy` on `PATH` or without a login the
  picker falls back to the curated `FALLBACK_MODELS` list.
- **Two Antigravity plugins cannot both register**: if another Antigravity provider
  plugin is installed, disable or remove one of them.

## Tests

```sh
./scripts/verify.sh
```

Nine unit tests cover the `agy models` / `agy usage` parsers (literal `\t` separators,
banner, bare ids), the quota inversion fix, `_prefer_explicit_model_ids` and the vision
declaration — no network and no credentials.

## License

MIT. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md) for the originality, `agy`
non-distribution and no-credential-reads statements.
