import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

# Isolate storage and force mock mode before the app is imported.
_TMP = Path(tempfile.mkdtemp(prefix="repolens-tests-"))
os.environ["REPOLENS_DATA_DIR"] = str(_TMP / "data")
os.environ["REPOLENS_OUTPUT_DIR"] = str(_TMP / "generated")
os.environ["AI_PROVIDER"] = "mock"
for key in ("ANTHROPIC_API_KEY", "FABLE_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
    os.environ.pop(key, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"


@pytest.fixture()
def repo(tmp_path) -> Path:
    """A fresh copy of the fixture repository (tests may add files to it)."""
    dst = tmp_path / "sample_repo"
    shutil.copytree(FIXTURE, dst)
    return dst


@pytest.fixture(scope="session")
def scanned():
    from app import config, scanner

    return scanner.scan(str(FIXTURE), config.load_settings())
