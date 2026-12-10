import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from ajustes import cargar_ajustes  # noqa: E402
from catalogo import Catalogo  # noqa: E402


@pytest.fixture(scope="session")
def ajustes():
    return cargar_ajustes()


@pytest.fixture(scope="session")
def catalogo(ajustes):
    return Catalogo(ajustes[0])
