"""Búsqueda semántica: similitud coseno entre el embedding de la consulta y los de los fragmentos."""

from __future__ import annotations

import numpy as np

from configuracion import Configuracion
from llm import generar_embeddings
from procesamiento import Fragmento
from resultados import Resultado


def similitud_coseno_vectorizada(consulta: np.ndarray, matriz: np.ndarray) -> np.ndarray:
    """Calcula el coseno entre un vector y cada fila de una matriz en una sola operación.

    No presupone que los vectores estén normalizados: divide por sus normas.
    """
    denominador = np.linalg.norm(matriz, axis=1) * np.linalg.norm(consulta)
    denominador[denominador == 0] = 1.0
    return (matriz @ consulta) / denominador


class IndiceSemantico:
    """Índice vectorial en memoria sobre una lista de fragmentos.

    La fila ``i`` de ``matriz`` debe corresponder al fragmento ``i``. La búsqueda
    es exhaustiva (compara contra todos los fragmentos), solución adecuada para
    cientos o miles de fragmentos. Para volúmenes mayores se emplean índices
    aproximados o servicios especializados.
    """

    def __init__(
        self, fragmentos: list[Fragmento], matriz: np.ndarray, cliente, cfg: Configuracion
    ):
        if len(fragmentos) != matriz.shape[0]:
            raise ValueError(
                f"La matriz tiene {matriz.shape[0]} filas y hay {len(fragmentos)} fragmentos."
            )
        self.fragmentos = fragmentos
        self.matriz = matriz
        self.cliente = cliente
        self.cfg = cfg

    def vectorizar_consulta(self, consulta: str) -> np.ndarray:
        """Genera el embedding de la consulta con el mismo modelo que los fragmentos."""
        return generar_embeddings(self.cliente, self.cfg, [consulta])[0]

    def buscar(self, consulta: str, k: int = 5) -> list[Resultado]:
        """Devuelve los ``k`` fragmentos más cercanos a la consulta."""
        puntajes = similitud_coseno_vectorizada(self.vectorizar_consulta(consulta), self.matriz)
        orden = np.argsort(-puntajes)[:k]
        return [
            Resultado(rango=posicion + 1, puntaje=float(puntajes[i]), fragmento=self.fragmentos[i])
            for posicion, i in enumerate(orden)
        ]
