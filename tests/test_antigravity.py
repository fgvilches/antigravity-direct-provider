"""Unit tests for the antigravity model-provider plugin.

Run with the Hermes interpreter (the plugin imports ``providers`` / ``agent``):

    python -m pytest tests -q

or directly: ``python tests/test_antigravity.py``.

The bootstrap below makes the same file work from both layouts it is expected to run in:

* the checkout — ``<repo>/tests/test_antigravity.py`` (the repo dir is named after the repo,
  so ``import antigravity`` cannot resolve from a bare ``sys.path`` entry);
* the installed plugin — ``~/.hermes/plugins/model-providers/antigravity/tests/`` (a plain
  import off the plugin's parent resolves there, and the hermes-agent tree sits above it).
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

_TESTS_DIR = Path(__file__).resolve().parent
#: The plugin root: the repo checkout while developing, the installed plugin dir otherwise.
_PLUGIN_ROOT = _TESTS_DIR.parent


def _find_hermes_agent() -> Path | None:
    """Locate the hermes-agent tree the plugin's imports live in.

    Walks up from this file until a directory contains
    ``hermes-agent/agent/account_usage.py``, then tries ``HERMES_HOME`` and
    ``$HOME/.hermes`` — a checkout on the Desktop sits outside the profile home, so
    nothing above it can hold the tree.
    """
    candidates: list[Path] = [
        ancestor / "hermes-agent" for ancestor in Path(__file__).resolve().parents
    ]
    for home in (os.environ.get("HERMES_HOME"), os.path.join(os.path.expanduser("~"), ".hermes")):
        if home:
            candidates.append(Path(home) / "hermes-agent")
    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if (candidate / "agent" / "account_usage.py").is_file():
            return candidate
    return None


def _bootstrap() -> None:
    hermes_agent = _find_hermes_agent()
    if hermes_agent is None:
        # A Hermes venv (editable install) can still provide ``providers`` / ``agent``.
        print(
            "warning: hermes-agent tree not found; relying on an installed hermes_agent",
            file=sys.stderr,
        )
    elif str(hermes_agent) not in sys.path:
        sys.path.insert(0, str(hermes_agent))

    if str(_PLUGIN_ROOT) not in sys.path:
        sys.path.insert(0, str(_PLUGIN_ROOT))
    if "antigravity" in sys.modules:
        return
    if _PLUGIN_ROOT.name == "antigravity":
        # Installed layout: the plugin dir keeps the provider name, so a plain import off
        # its parent resolves to this very file.
        parent = str(_PLUGIN_ROOT.parent)
        if parent not in sys.path:
            sys.path.insert(0, parent)
        return
    # Checkout layout: the repo carries the repo name, so load ``__init__.py`` under the
    # provider's own module name instead of hoping the directory is importable.
    spec = importlib.util.spec_from_file_location("antigravity", _PLUGIN_ROOT / "__init__.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load the plugin from {_PLUGIN_ROOT / '__init__.py'}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["antigravity"] = module
    spec.loader.exec_module(module)


_bootstrap()

from antigravity import (  # noqa: E402
    FALLBACK_MODELS,
    _parse_model_lines,
    _parse_usage_rows,
    _prefer_explicit_model_ids,
)

# A real ``agy models`` answer on agy 1.5.x: banner, literal backslash-t separators, mixed
# families and tiers.
AGY_MODELS_RAW = """Fetching available models...
gemini-4-neon-high\\tGemini 4 Neon (High)
gemini-4-neon-medium\\tGemini 4 Neon (Medium)
gemini-4-carbon-low\\tGemini 4 Carbon (Low)
claude-sonnet-5-5-high\\tClaude Sonnet 5.5 (High)
"""

AGY_USAGE_RAW = """Gemini Models\\tWeekly Limit Remaining\\t100%\\t2026-12-24T03:59:11Z
Claude and GPT models\\tFive Hour Limit Remaining\\t97%\\t2026-12-17T10:25:16Z
Claude and GPT models\\tWeekly Limit Remaining\\t99%\\t2026-12-24T05:25:16Z
"""


def test_parse_model_lines_skips_banner_and_splits_literal_tab() -> None:
    rows = _parse_model_lines(AGY_MODELS_RAW)
    assert [model_id for model_id, _ in rows] == [
        "gemini-4-neon-high",
        "gemini-4-neon-medium",
        "gemini-4-carbon-low",
        "claude-sonnet-5-5-high",
    ]
    assert rows[0][1] == "Gemini 4 Neon (High)"


def test_parse_model_lines_accepts_real_tabs_and_bare_ids() -> None:
    rows = _parse_model_lines("gemini-4-neon-low\tGemini 4 Neon (Low)\nclaude-opus-5-5-low\n")
    assert rows == [
        ("gemini-4-neon-low", "Gemini 4 Neon (Low)"),
        ("claude-opus-5-5-low", "claude-opus-5-5-low"),
    ]


def test_parse_model_lines_ignores_noise() -> None:
    assert _parse_model_lines("") == []
    assert _parse_model_lines("Fetching available models...\n") == []
    assert _parse_model_lines("error: not signed in\n") == []


def test_fallback_mirrors_agy_models_exactly() -> None:
    """The curated list must equal ``agy models`` id-for-id, order included."""
    ids = [model_id for model_id, _ in _parse_model_lines(AGY_MODELS_RAW)]
    assert [m for m in FALLBACK_MODELS if m in ids] == ids


def test_parse_usage_rows_builds_windows() -> None:
    """agy reports LIMIT REMAINING; ``used_percent`` must be the complement."""
    windows = _parse_usage_rows(AGY_USAGE_RAW)
    assert [w.label for w in windows] == [
        "Gemini Models · Weekly",
        "Claude and GPT models · Five Hour",
        "Claude and GPT models · Weekly",
    ]
    # 100 % remaining -> 0 % used, 97 % -> 3 %, 99 % -> 1 % (never 99 % used).
    assert [w.used_percent for w in windows] == [0.0, 3.0, 1.0]
    assert [w.detail for w in windows] == ["0%", "3%", "1%"]
    assert windows[0].reset_at is not None and windows[0].reset_at.year == 2026
    assert all(w.scope == "model" for w in windows)


def _agy_session_new() -> dict:
    """The two model vocabularies agy advertises in ``session/new``."""
    tiers = [
        {"modelId": "gemini-4-neon-high", "name": "Gemini 4 Neon (High)"},
        {"modelId": "claude-sonnet-5-5-medium", "name": "Claude Sonnet 5.5 (Medium)"},
    ]
    return {
        "sessionId": "s1",
        "configOptions": [
            {
                "id": "model",
                "category": "model",
                "options": [
                    {"value": "gemini-4-neon", "name": "Gemini 4 Neon"},
                    {"value": "claude-sonnet-5-5", "name": "Claude Sonnet 5.5"},
                ],
            },
            {"id": "mode", "category": "mode", "options": [{"value": "default"}]},
        ],
        "models": {"availableModels": tiers, "currentModelId": "gemini-4-neon-high"},
    }


def test_prefer_explicit_model_ids_drops_family_vocabulary() -> None:
    session = _agy_session_new()
    _prefer_explicit_model_ids(session)
    categories = [opt.get("id") for opt in session["configOptions"]]
    assert "model" not in categories, "family-level model option must be dropped"
    assert "mode" in categories, "unrelated options must survive"
    assert session["models"]["availableModels"], "tier vocabulary must be untouched"


def test_prefer_explicit_model_ids_keeps_matching_vocabulary() -> None:
    session = _agy_session_new()
    # A server already advertising the tier ids keeps its option (and no set_model rewrite).
    session["configOptions"][0]["options"] = [{"value": "claude-sonnet-5-5-medium"}]
    _prefer_explicit_model_ids(session)
    assert any(opt.get("id") == "model" for opt in session["configOptions"])


def test_prefer_explicit_model_ids_is_a_noop_without_tiers() -> None:
    session = _agy_session_new()
    session["models"] = {}
    before = list(session["configOptions"])
    _prefer_explicit_model_ids(session)
    assert session["configOptions"] == before


def test_vision_is_declared_off() -> None:
    """The ACP prompt bridge is text-only; claiming vision would silently drop images."""
    from providers import get_provider_profile

    profile = get_provider_profile("antigravity")
    assert profile is not None
    assert profile.supports_vision is False
    assert all(cap["supports_vision"] is False for cap in profile.model_capabilities.values())


def _main() -> int:
    failures = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
            print(f"PASS  {name}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL  {name}: {exc}")
    print(f"\n{failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_main())
