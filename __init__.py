"""Google Antigravity provider for Hermes Agent — driven through the official ``agy`` CLI.

The Antigravity CLI speaks the Agent Client Protocol (ACP) on stdio (``agy acp``), so this
plugin does not implement a wire protocol of its own: inference goes through Hermes' public
:class:`agent.acp_client.ACPClient`, which opens one short-lived ACP session per request,
applies the requested model over ACP and returns the standard OpenAI-client shape.

The model catalog comes from the CLI itself (``agy models``), so the picker always shows
exactly what the logged-in account can actually call — including the reasoning tier baked
into each id (``claude-sonnet-5-5-high``, ``gemini-4-neon-medium``, …).

The plugin never reads, copies or stores Antigravity's OAuth token: sign-in belongs to
``agy login``.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import shutil
import subprocess
import threading
from datetime import datetime, timezone
from typing import Any

from providers import register_provider
from providers.base import ProviderProfile

logger = logging.getLogger(__name__)

#: Provider slug. ``agy`` / ``google-antigravity`` / ``antigravity-oauth`` resolve to it too.
PROVIDER_NAME = "antigravity"

#: Env vars that override the binary, in priority order.
COMMAND_ENV_VARS = ("ANTIGRAVITY_COMMAND", "AGY_CLI_PATH", "ANTIGRAVITY_CLI_PATH")

#: Env var that overrides the argv tail (shlex-split).
ARGS_ENV_VAR = "ANTIGRAVITY_ARGS"

#: Context window reported by agy's own ``usage_update`` for every model it serves (1M for
#: Gemini 4 and Claude 5.5 alike). Override per install with ``ANTIGRAVITY_CONTEXT_LENGTH``.
DEFAULT_CONTEXT_LENGTH = 1_000_000

#: How long a parsed ``agy models`` / ``agy usage`` answer stays hot. The picker can ask for
#: both in one build; spawning the CLI twice for that is pure latency.
_CATALOG_TTL_S = 300.0

#: Curated list shown when the CLI cannot answer (not signed in, no network, CLI missing).
#: Mirrors ``agy models`` on agy 1.5.x exactly — same ids, same order — so the picker reads the
#: same whether the CLI is answering or not (the core merges curated-first for this provider).
FALLBACK_MODELS: tuple[str, ...] = (
    "gemini-4-neon-high",
    "gemini-4-neon-xhigh",
    "gemini-4-neon-medium",
    "gemini-4-neon-low",
    "gemini-4-carbon-medium",
    "gemini-4-carbon-high",
    "gemini-4-carbon-low",
    "gemini-4-hydrogen-high",
    "gemini-4-hydrogen-xhigh",
    "gemini-4-hydrogen-medium",
    "gemini-4-hydrogen-low",
    "gemini-pro-orchestrator-neon",
    "gemini-pro-orchestrator",
    "gemini-pro-orchestrator-argon",
    "claude-opus-5-5-low",
    "claude-opus-5-5-medium",
    "claude-opus-5-5-high",
    "claude-sonnet-5-5-low",
    "claude-sonnet-5-5-medium",
    "claude-sonnet-5-5-high",
)

#: Short names resolved by ``/model <alias>`` when this provider is active. Antigravity bakes
#: the reasoning tier into the id, so an alias has to name one concrete id.
MODEL_ALIASES: dict[str, str] = {
    "antigravity-default": "gemini-4-neon-medium",
    "neon": "gemini-4-neon-medium",
    "carbon": "gemini-4-carbon-medium",
    "hydrogen": "gemini-4-hydrogen-medium",
    "sonnet": "claude-sonnet-5-5-medium",
    "opus": "claude-opus-5-5-medium",
}

_LOCK = threading.Lock()
_MODEL_CACHE: dict[str, Any] = {"at": 0.0, "rows": None}
_USAGE_CACHE: dict[str, Any] = {"at": 0.0, "snapshot": None}


# ── CLI plumbing ──────────────────────────────────────────────────────────────


def resolve_agy_command() -> str:
    """The agy binary: env override first, then ``agy`` on PATH."""
    for name in COMMAND_ENV_VARS:
        if value := os.environ.get(name, "").strip():
            return value
    return "agy"


def resolve_agy_args() -> list[str]:
    """Argv tail for inference; ``ANTIGRAVITY_ARGS`` wins over the ACP default."""
    if override := os.environ.get(ARGS_ENV_VAR, "").strip():
        import shlex

        return shlex.split(override)
    return ["acp"]


def _run(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _parse_model_lines(raw: str) -> list[tuple[str, str]]:
    """``agy models`` rows → ``[(model_id, label), ...]``.

    agy separates the two fields with a literal backslash-t (not a real tab), so accept both
    spellings. The ``Fetching available models...`` banner and any line without an id are
    dropped.
    """
    rows: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw_line in (raw or "").splitlines():
        line = raw_line.strip()
        if not line or "fetching" in line.lower():
            continue
        parts = re.split(r"\\t|\t", line, maxsplit=1)
        if len(parts) == 2 and parts[0].strip():
            model_id, label = parts[0].strip(), parts[1].strip()
        else:
            tokens = line.split(None, 1)
            # A bare model id with no label is still a valid row.
            if len(tokens) == 2 and re.match(r"^[a-z0-9][a-z0-9._/-]*$", tokens[0], re.I):
                model_id, label = tokens[0], tokens[1]
            elif re.match(r"^[a-z0-9][a-z0-9._/-]*$", tokens[0] if tokens else "", re.I):
                model_id, label = tokens[0], tokens[0]
            else:
                continue
        if model_id in seen:
            continue
        seen.add(model_id)
        rows.append((model_id, label or model_id))
    return rows


def _fetch_model_rows(timeout: float = 25.0) -> list[tuple[str, str]]:
    """Live ``agy models`` rows, cached for ``_CATALOG_TTL_S``. ``[]`` when the CLI cannot answer."""
    now = datetime.now(timezone.utc).timestamp()
    with _LOCK:
        cached = _MODEL_CACHE["rows"]
        if cached is not None and now - float(_MODEL_CACHE["at"]) < _CATALOG_TTL_S:
            return cached
    try:
        result = _run([resolve_agy_command(), "models"], timeout=timeout)
        rows = _parse_model_lines(result.stdout or "")
        if not rows and result.returncode != 0:
            logger.debug(
                "agy models failed (rc=%s): %s", result.returncode, (result.stderr or "").strip()[:300]
            )
    except Exception as exc:  # noqa: BLE001 - a missing/broken CLI must not break the picker
        logger.debug("agy models raised %s: %s", type(exc).__name__, exc)
        rows = []
    with _LOCK:
        _MODEL_CACHE["at"] = datetime.now(timezone.utc).timestamp()
        _MODEL_CACHE["rows"] = rows
    return rows


def _inferencing() -> bool:
    """Whether ``agy`` resolves (the structural gate Hermes uses for ``external_process``)."""
    return shutil.which(resolve_agy_command()) is not None


def _signed_in(timeout: float = 25.0) -> tuple[bool, str]:
    """Whether the CLI can list the account's models — its own live login check."""
    if not _inferencing():
        return False, f"{resolve_agy_command()} is not on PATH"
    rows = _fetch_model_rows(timeout=timeout)
    if rows:
        return True, f"{len(rows)} models available"
    return False, "agy did not return a model list (run `agy login`)"


# ── Client ────────────────────────────────────────────────────────────────────

_CLIENT_CLASS: type | None = None


def _client_class() -> type:
    """Build (once) the ACP client subclass.

    Imported lazily: provider discovery runs while ``hermes_cli.config`` is still initialising,
    and ``agent.acp_client`` transitively imports it.
    """
    global _CLIENT_CLASS
    if _CLIENT_CLASS is None:
        from agent.acp_client import ACPClient

        class AntigravityACPClient(ACPClient):
            default_command = "agy"
            default_args = ("acp",)
            command_env_vars = COMMAND_ENV_VARS
            args_env_var = ARGS_ENV_VAR
            marker_base_url = "acp://antigravity"
            placeholder_model = "antigravity"
            label = "Google Antigravity (agy)"
            missing_command_hint = (
                "Install the Antigravity CLI (https://antigravity.google/cli), "
                f"or set {'/'.join(COMMAND_ENV_VARS)}."
            )
            auth_required_hint = "Run `agy login` and retry."

            @contextlib.contextmanager
            def _session(self, timeout_seconds, *, allow_file_requests=True):
                with super()._session(
                    timeout_seconds, allow_file_requests=allow_file_requests
                ) as (session, request):
                    _prefer_explicit_model_ids(session)
                    yield session, request

        _CLIENT_CLASS = AntigravityACPClient
    return _CLIENT_CLASS


def _prefer_explicit_model_ids(session: dict[str, Any]) -> None:
    """Make ``session/set_model`` the path Hermes' model choice takes on agy.

    agy advertises **two** model vocabularies in ``session/new``:

    * ``configOptions[model]`` — UI families (``gemini-4-neon``, ``claude-sonnet-5-5``, …);
    * ``models.availableModels`` — the tier-baked ids ``agy models`` lists
      (``gemini-4-neon-high``, ``claude-sonnet-5-5-medium``, …).

    ``ACPClient._model_selection_request`` prefers ``configOptions``, so a tier id is "not
    offered" there and the selection silently degrades to the session default — every turn
    would run the same model no matter what the picker said. Dropping the family-level
    option (only when its vocabulary is not already the tier one) hands the choice to
    ``models.availableModels`` + ``session/set_model``, which is the vocabulary Hermes
    exposes and the one agy accepts verbatim. ``list_models()`` reads the same session, so
    it then answers the tier ids too.
    """
    options = session.get("configOptions")
    if not isinstance(options, list) or not options:
        return
    available = (session.get("models") or {}).get("availableModels") or []
    tier_ids = {
        str(entry.get("modelId") or "").strip()
        for entry in available
        if isinstance(entry, dict)
    }
    tier_ids.discard("")
    if not tier_ids:
        return  # no explicit vocabulary to fall back to: leave configOptions alone
    kept: list[Any] = []
    for option in options:
        if isinstance(option, dict) and (
            option.get("id") == "model" or option.get("category") == "model"
        ):
            declared = {
                str(entry.get("value") or "").strip()
                for entry in (option.get("options") or [])
                if isinstance(entry, dict)
            }
            if declared and declared <= tier_ids:
                kept.append(option)  # already the tier vocabulary
            # else: family-level option, dropped on purpose
            continue
        kept.append(option)
    session["configOptions"] = kept


# ── Profile ───────────────────────────────────────────────────────────────────


class AntigravityProfile(ProviderProfile):
    """Antigravity served by the ``agy`` CLI over ACP."""

    def create_client(self, **client_kwargs: Any) -> Any:
        return _client_class()(**client_kwargs)

    def fetch_models(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 8.0,
    ) -> list[str] | None:
        """Live ids from ``agy models``; ``None`` lets the core fall back to ``fallback_models``."""
        rows = _fetch_model_rows(timeout=max(timeout, 25.0))
        return [model_id for model_id, _ in rows] or None

    def discover_models(self, **kwargs: Any) -> list[dict[str, Any]] | None:
        """The account's live picker as ``[{id, label, note}]``, straight from ``agy models``."""
        rows = _fetch_model_rows(timeout=25.0)
        if not rows:
            return None
        return [{"id": model_id, "label": label, "note": ""} for model_id, label in rows]

    def setup_status(self, **kwargs: Any) -> dict[str, Any] | None:
        """Gate for ``hermes model`` / the Desktop card: binary present + signed in."""
        available = _inferencing()
        command = resolve_agy_command()
        if not available:
            return {
                "available": False,
                "logged_in": False,
                "plan": "",
                "detail": f"{command} is not on PATH — install the Antigravity CLI.",
                "login_command": f"{command} login",
            }
        logged_in, detail = _signed_in()
        return {
            "available": True,
            "logged_in": logged_in,
            "plan": "Google Antigravity",
            "detail": detail,
            "login_command": f"{command} login",
        }

    def missing_credentials_hint(self) -> str | None:
        return "Sign in with `agy login` (Google Antigravity), then retry."

    def fetch_account_usage(self, *, api_key: str | None = None, base_url: str | None = None) -> Any:
        """``/usage`` numbers from ``agy usage`` — weekly / five-hour windows per model family."""
        from agent.account_usage import AccountUsageSnapshot, AccountUsageWindow

        now = datetime.now(timezone.utc).timestamp()
        with _LOCK:
            cached = _USAGE_CACHE["snapshot"]
            if cached is not None and now - float(_USAGE_CACHE["at"]) < _CATALOG_TTL_S:
                return cached
        try:
            result = _run([resolve_agy_command(), "usage"], timeout=8.0)
            windows = _parse_usage_rows(result.stdout or "")
        except Exception as exc:  # noqa: BLE001
            logger.debug("agy usage failed: %s", exc)
            return None
        if not windows:
            return None
        snapshot = AccountUsageSnapshot(
            provider=PROVIDER_NAME,
            source="antigravity_cli",
            fetched_at=datetime.now(timezone.utc),
            windows=tuple(windows),
        )
        with _LOCK:
            _USAGE_CACHE["at"] = datetime.now(timezone.utc).timestamp()
            _USAGE_CACHE["snapshot"] = snapshot
        return snapshot

    def get_model_context_length(self, model: str) -> int | None:
        """1M tokens — the window agy reports for every model it serves."""
        if raw := os.environ.get("ANTIGRAVITY_CONTEXT_LENGTH", "").strip():
            try:
                if (value := int(raw)) > 0:
                    return value
            except ValueError:
                pass
        return DEFAULT_CONTEXT_LENGTH

    def supported_reasoning_efforts(self, model: str | None) -> tuple[str, ...] | None:
        """No effort control: agy bakes the tier into the model id (``…-low/-medium/-high``)."""
        return ()

    def get_usage_cost(self, model: str, usage: Any) -> Any | None:
        """Antigravity is plan-backed: no per-token price to report."""
        return None


def _parse_usage_rows(raw: str) -> list[Any]:
    """``agy usage`` TSV rows → ``AccountUsageWindow`` entries.

    agy prints **limit remaining** (``Weekly Limit Remaining 99%``; the JSON twin carries
    ``remaining_fraction: 0.987``), while ``AccountUsageWindow.used_percent`` is read as
    0..100 **used** by every Hermes surface. The inversion happens here, at the boundary:
    writing the raw figure into ``used_percent`` reports a fresh quota as an exhausted one.
    """
    from agent.account_usage import AccountUsageWindow

    windows: list[Any] = []
    seen: set[str] = set()
    for line in (raw or "").splitlines():
        parts = re.split(r"\\t|\t", line.strip())
        if len(parts) < 3:
            continue
        family, window_name, percent = parts[0].strip(), parts[1].strip(), parts[2].strip()
        reset_raw = parts[3].strip() if len(parts) > 3 else ""
        if not family or "remaining" not in window_name.lower():
            continue
        try:
            remaining = float(percent.rstrip("%"))
        except ValueError:
            continue
        used = max(0.0, min(100.0, 100.0 - remaining))
        reset_at = None
        if reset_raw:
            try:
                reset_at = datetime.fromisoformat(reset_raw.replace("Z", "+00:00"))
            except ValueError:
                reset_at = None
        short = re.sub(r"\s*limit remaining\s*", "", window_name, flags=re.I).strip() or window_name
        label = f"{family} · {short}"
        if label in seen:
            continue
        seen.add(label)
        windows.append(
            AccountUsageWindow(
                label=label,
                used_percent=used,
                reset_at=reset_at,
                detail=f"{used:g}%",
                # Each window caps one model family, never the whole login.
                scope="model",
            )
        )
    return windows


def _model_capabilities() -> dict[str, dict[str, Any]]:
    """Per-model declarations for the ids agy serves.

    ``supports_vision`` is False on purpose: the ACP prompt bridge is text-only (verified with
    a red/green test image), so Hermes must not route images here expecting pixels to arrive.
    """
    capabilities: dict[str, dict[str, Any]] = {}
    for model_id in FALLBACK_MODELS:
        capabilities[model_id] = {
            "supports_reasoning": True,
            "supports_vision": False,
            "supports_tools": True,
            "context_window": DEFAULT_CONTEXT_LENGTH,
            "model_family": "antigravity",
        }
    return capabilities


antigravity_profile = AntigravityProfile(
    name=PROVIDER_NAME,
    aliases=("agy", "google-antigravity", "antigravity-agy"),
    display_name="Google Antigravity",
    # Rendered verbatim as the picker row (provider_catalog prefers the profile description
    # over the canonical tui_desc), so it carries the label like every built-in row does.
    description=(
        "Google Antigravity (Gemini 4, Claude 5.5 and Orchestrator models on your "
        "Antigravity plan, via the official agy CLI)"
    ),
    signup_url="https://antigravity.google/cli",
    base_url="acp://antigravity",
    api_mode="chat_completions",
    auth_type="external_process",
    process_command="agy",
    process_args=("acp",),
    process_command_env_vars=COMMAND_ENV_VARS,
    process_args_env_var=ARGS_ENV_VAR,
    login_args=("login",),
    supports_streaming=True,
    # Vision is NOT wired: ACPClient's prompt bridge renders text parts only, so an attached
    # image is dropped before it reaches agy (verified — see README "Known limitations").
    # Declaring True here would make Hermes route images to a model that never sees them.
    supports_vision=False,
    supports_model_listing=True,
    supports_health_check=False,
    default_aux_model="gemini-4-neon-low",
    fallback_models=FALLBACK_MODELS,
    model_aliases=MODEL_ALIASES,
    model_capabilities=_model_capabilities(),
    account_card={
        "name": "Google Antigravity",
        "flow": "agy",
        "cli_command": "agy login",
        "docs_url": "https://antigravity.google/cli",
    },
)

register_provider(antigravity_profile)
