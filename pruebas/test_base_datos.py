"""Integración con SQL Server. Se omite si la base no está activa."""

import pytest

from conexion_db import cargar_configuracion_db, conectar
from verificacion import verificar


def test_permisos_y_contrato(ajustes):
    try:
        cfg = cargar_configuracion_db()
        with conectar(cfg):
            pass
    except Exception as exc:
        pytest.skip(f"Base de datos no disponible: {type(exc).__name__}")
    fallos = [f"{titulo}: {detalle}" for ok, titulo, detalle in verificar(*ajustes, cfg) if not ok]
    assert not fallos, "\n".join(fallos)
