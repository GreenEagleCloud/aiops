import shutil
from pathlib import Path

import pytest

from SDLC.config import Budgets, ExecBackend, SdlcConfig
from SDLC.workspace import checkout

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "sample_repo"


@pytest.fixture
def cfg(tmp_path) -> SdlcConfig:
    return SdlcConfig(repo="local/sample", issue_number=1, exec_backend=ExecBackend.LOCAL,
                      budgets=Budgets(max_files_changed=3, command_timeout_s=120), workdir=tmp_path / "work")


@pytest.fixture
def ws(cfg):
    if not shutil.which("git"):
        pytest.skip("git not installed")
    return checkout(cfg, str(SAMPLE))


def tool(ws, role: str, name: str):
    return {f.__name__: f for f in ws.tools_for(role)}[name]
