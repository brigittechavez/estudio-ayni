"""Estructura común de los resultados de una búsqueda documental."""

from __future__ import annotations

from dataclasses import dataclass

from procesamiento import Fragmento


@dataclass
class Resultado:
    """Fragmento recuperado, con su posición en el ranking y su puntaje de similitud."""

    rango: int
    puntaje: float
    fragmento: Fragmento
