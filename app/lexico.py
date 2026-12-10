"""Búsqueda léxica: Bag of Words, TF-IDF y ranking por similitud coseno.

La implementación usa únicamente NumPy para que el mecanismo sea visible.
Librerías como scikit-learn ofrecen equivalentes optimizados.
"""

from __future__ import annotations

from collections import Counter

import numpy as np

from procesamiento import Fragmento, preprocesar
from resultados import Resultado


def extraer_terminos(texto: str, ngramas: tuple[int, ...] = (1,)) -> list[str]:
    """Convierte un texto en términos: unigramas y, opcionalmente, n-gramas.

    Con ``ngramas=(1, 2)`` se agregan bigramas (pares de palabras consecutivas),
    que capturan expresiones como "stock mínimo" o "días hábiles".
    """
    tokens = preprocesar(texto)
    terminos: list[str] = []
    for n in ngramas:
        if n == 1:
            terminos.extend(tokens)
        else:
            terminos.extend(" ".join(tokens[i : i + n]) for i in range(len(tokens) - n + 1))
    return terminos


def matriz_bolsa_de_palabras(textos: list[str]) -> tuple[list[str], np.ndarray]:
    """Construye la matriz término-documento con conteos (Bag of Words).

    Devuelve el vocabulario ordenado y una matriz de forma (n_textos, n_términos).
    """
    documentos = [extraer_terminos(t) for t in textos]
    vocabulario = sorted({t for d in documentos for t in d})
    posicion = {t: i for i, t in enumerate(vocabulario)}
    matriz = np.zeros((len(documentos), len(vocabulario)), dtype=np.float32)
    for i, terminos in enumerate(documentos):
        for termino, conteo in Counter(terminos).items():
            matriz[i, posicion[termino]] = conteo
    return vocabulario, matriz


def similitud_coseno(a: np.ndarray, b: np.ndarray) -> float:
    """Coseno del ángulo entre dos vectores: 1 indica igual dirección, 0 ortogonalidad."""
    norma = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / norma) if norma > 0 else 0.0


class IndiceTfIdf:
    """Índice de búsqueda léxica sobre una lista de fragmentos.

    Ponderación aplicada:
        tf  = 1 + ln(conteo)                      (atenuación logarítmica)
        idf = ln((1 + N) / (1 + df)) + 1          (suavizado)
    Cada fila se normaliza a longitud 1, de modo que el producto punto entre
    un fragmento y la consulta equivale a su similitud coseno.
    """

    def __init__(self, fragmentos: list[Fragmento], ngramas: tuple[int, ...] = (1,)):
        self.fragmentos = fragmentos
        self.ngramas = ngramas

        documentos = [extraer_terminos(f.texto_indexable, ngramas) for f in fragmentos]
        self.vocabulario = {t: i for i, t in enumerate(sorted({t for d in documentos for t in d}))}

        conteos = np.zeros((len(documentos), len(self.vocabulario)), dtype=np.float32)
        for i, terminos in enumerate(documentos):
            for termino, conteo in Counter(terminos).items():
                conteos[i, self.vocabulario[termino]] = conteo

        n = len(documentos)
        frecuencia_documental = (conteos > 0).sum(axis=0)
        self.idf = (np.log((1 + n) / (1 + frecuencia_documental)) + 1).astype(np.float32)
        self.matriz = self._ponderar(conteos)

    def _ponderar(self, conteos: np.ndarray) -> np.ndarray:
        """Aplica tf-idf y normaliza cada fila."""
        tf = np.where(conteos > 0, 1 + np.log(np.maximum(conteos, 1)), 0)
        tfidf = tf * self.idf
        normas = np.linalg.norm(tfidf, axis=1, keepdims=True)
        normas[normas == 0] = 1
        return (tfidf / normas).astype(np.float32)

    @property
    def dispersion(self) -> float:
        """Proporción de celdas nulas de la matriz (sparsity)."""
        return float((self.matriz == 0).mean())

    def vectorizar_consulta(self, consulta: str) -> np.ndarray | None:
        """Convierte la consulta en un vector del mismo espacio que los fragmentos.

        Los términos ausentes del vocabulario se ignoran. Si ninguno existe,
        devuelve ``None``: la búsqueda léxica no puede responder.
        """
        conteos = np.zeros((1, len(self.vocabulario)), dtype=np.float32)
        for termino, conteo in Counter(extraer_terminos(consulta, self.ngramas)).items():
            if termino in self.vocabulario:
                conteos[0, self.vocabulario[termino]] = conteo
        if not conteos.any():
            return None
        return self._ponderar(conteos)[0]

    def buscar(self, consulta: str, k: int = 5) -> list[Resultado]:
        """Devuelve los ``k`` fragmentos más similares con puntaje mayor que cero."""
        vector = self.vectorizar_consulta(consulta)
        if vector is None:
            return []
        puntajes = self.matriz @ vector
        orden = np.argsort(-puntajes)[:k]
        return [
            Resultado(rango=posicion + 1, puntaje=float(puntajes[i]), fragmento=self.fragmentos[i])
            for posicion, i in enumerate(orden)
            if puntajes[i] > 0
        ]
