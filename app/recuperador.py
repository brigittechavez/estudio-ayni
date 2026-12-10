"""Recuperador documental: combina búsqueda semántica y léxica.

Los embeddings captan el significado; TF-IDF con bigramas acierta códigos y
términos exactos. Ambos rankings se fusionan con Reciprocal Rank Fusion:

    puntaje(fragmento) = suma de 1 / (60 + posición en cada ranking)
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from almacen_embeddings import obtener_embeddings
from configuracion import Configuracion
from documentos import cargar_documentos
from lexico import IndiceTfIdf
from llm import generar_embeddings
from procesamiento import Fragmento, fragmentar_corpus
from resultados import Resultado
from semantico import similitud_coseno_vectorizada

K_RRF = 60
CANDIDATOS = 30


class RecuperadorHibrido:
    """Índice documental en memoria. ``puntaje`` es siempre la similitud coseno."""

    def __init__(
        self, fragmentos: list[Fragmento], matriz: np.ndarray, cliente, cfg: Configuracion
    ):
        if len(fragmentos) != matriz.shape[0]:
            raise ValueError("La matriz de embeddings no corresponde a los fragmentos.")
        self.fragmentos = fragmentos
        self.matriz = matriz
        self.lexico = IndiceTfIdf(fragmentos, ngramas=(1, 2))
        self._posicion = {f.id: i for i, f in enumerate(fragmentos)}
        # Atributo sustituible: el caché lo envuelve.
        self.vectorizar = lambda textos: generar_embeddings(cliente, cfg, textos)

    def _ordenar(self, consulta: str, vector: np.ndarray, modo: str) -> list[tuple[int, float]]:
        similitudes = similitud_coseno_vectorizada(vector, self.matriz)
        rankings = [[int(i) for i in np.argsort(-similitudes)[:CANDIDATOS]]]
        if modo == "hibrido":
            rankings.append(
                [self._posicion[r.fragmento.id] for r in self.lexico.buscar(consulta, CANDIDATOS)]
            )
        fusion: dict[int, float] = {}
        for ranking in rankings:
            for posicion, i in enumerate(ranking, start=1):
                fusion[i] = fusion.get(i, 0.0) + 1.0 / (K_RRF + posicion)
        orden = sorted(fusion, key=lambda i: (-fusion[i], -similitudes[i]))
        return [(i, float(similitudes[i])) for i in orden]

    def buscar_varias(
        self, consultas: list[str], k: int = 5, modo: str = "hibrido"
    ) -> list[Resultado]:
        """Busca varias consultas e intercala sus resultados sin repetir fragmentos.

        Así cada consulta obtiene representación en el contexto. La primera es la
        principal y encabeza la lista.
        """
        if not consultas:
            return []
        vectores = self.vectorizar(consultas)
        listas = [self._ordenar(c, v, modo) for c, v in zip(consultas, vectores)]
        elegidos: dict[int, float] = {}
        for nivel in range(max(map(len, listas))):
            for lista in listas:
                if len(elegidos) < k and nivel < len(lista):
                    i, similitud = lista[nivel]
                    elegidos.setdefault(i, similitud)
            if len(elegidos) >= k:
                break
        return [
            Resultado(rango=r, puntaje=s, fragmento=self.fragmentos[i])
            for r, (i, s) in enumerate(elegidos.items(), start=1)
        ]

    def buscar(self, consulta: str, k: int = 5, modo: str = "hibrido") -> list[Resultado]:
        return self.buscar_varias([consulta], k=k, modo=modo)


def construir_recuperador(
    cliente, cfg: Configuracion, carpeta_datos: Path, carpeta_cache: Path,
    tamano: int, solapamiento: int, forzar: bool = False,
) -> tuple[RecuperadorHibrido, bool]:
    """Lee, fragmenta y vectoriza el corpus. Indica si los embeddings vinieron del caché."""
    documentos = cargar_documentos(carpeta_datos)
    fragmentos = fragmentar_corpus(documentos, tamano, solapamiento)
    matriz, desde_cache = obtener_embeddings(cliente, cfg, fragmentos, carpeta_cache, forzar)
    return RecuperadorHibrido(fragmentos, matriz, cliente, cfg), desde_cache
