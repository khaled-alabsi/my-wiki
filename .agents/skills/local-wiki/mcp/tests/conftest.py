"""One throwaway vault per test, built on tmp_path. No test ever touches a real vault."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models.access_area import AccessArea          # noqa: E402
from models.server_context import ServerContext    # noqa: E402

INDEX = """# Test - Index

## Business Glossary

- **PIP** (aka product-information-paper) - Product Information Paper. The disclosure sheet handed to a client. -> `products/pip.md`

## Contents

- `regulatory/` - rules that bind the bank
- `products/` - the instruments themselves

## regulatory/

- Place here: regulation, supervisory requirements, and escalation thresholds.
- `regulatory/escalation.md` - who a breach goes to

## products/

- Place here: the instruments on offer and their disclosures.
- `products/pip.md` - the Product Information Paper
"""


@pytest.fixture
def vault(tmp_path) -> Path:
    """A minimal vault: an index, two notes, the machinery folders, and a file OUTSIDE it to try to reach."""

    root = tmp_path / "vault"
    (root / "regulatory").mkdir(parents=True)
    (root / "products").mkdir()
    (root / ".wiki").mkdir()
    (root / ".agents" / "skills" / "local-wiki" / "scripts").mkdir(parents=True)
    (root / "index.md").write_text(INDEX, encoding="utf-8")
    (root / "regulatory" / "escalation.md").write_text("# Escalation\n\n## Thresholds\n\n- Compliance above 100,000 EUR.\n", encoding="utf-8")
    (root / "products" / "pip.md").write_text("# PIP\n\nHanded over before the order.\n", encoding="utf-8")
    (tmp_path / "outside-secret.txt").write_text("OUTSIDE_SECRET_MARKER\n", encoding="utf-8")

    return root


@pytest.fixture
def context(vault) -> ServerContext:
    """Every capability granted, so a test that needs one never has to rebuild the context."""

    from models import access_modes

    return ServerContext(root=vault,
                         vault_name="test-vault",
                         index_name="index.md",
                         capabilities=frozenset(access_modes.CAPABILITIES),
                         scripts_directory=vault / ".agents/skills/local-wiki/scripts",
                         python_executable=sys.executable,
                         rag_executable=None,
                         command_timeout_s=10,
                         max_output_chars=8000,
                         ripgrep_executable="",
                         access_areas=(AccessArea(path=vault, is_writable=True),
                                       AccessArea(path=vault / ".wiki", is_writable=False)),
                         is_shell_guarded=True)
