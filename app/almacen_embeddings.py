"""Generación y almacenamiento en disco de los embeddings de los fragmentos.

Generar embeddings implica llamadas de pago a Azure. El almacén evita repetirlas:
los vectores se guardan junto con una huella (hash) del contenido que los originó
y solo se regeneran si el contenido, el modelo o los parámetros cambian.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from configuracion import Configuracion
from llm import generar_embeddings
from procesamiento import Fragmento

ARCHIVO_VECTORES = "embeddings.npy"
ARCHIVO_METADATOS = "embeddings.json"


def calcular_huella(fragmentos: list[Fragmento], deployment: str) -> str:
    """Calcula un hash del modelo y del texto de todos los fragmentos, en orden."""
    resumen = hashlib.sha256(deployment.encode("utf-8"))
    for f in fragmentos:
        resumen.update(f.id.encode("utf-8"))
        resumen.update(f.texto_indexable.encode("utf-8"))
    return resumen.hexdigest()


def guardar(carpeta: Path, fragmentos: list[Fragmento], matriz: np.ndarray, huella: str) -> None:
    """Persiste la matriz de embeddings y sus metadatos."""
    carpeta.mkdir(parents=True, exist_ok=True)
    np.save(carpeta / ARCHIVO_VECTORES, matriz)
    metadatos = {
        "huella": huella,
        "dimension": int(matriz.shape[1]),
        "ids": [f.id for f in fragmentos],
    }
    (carpeta / ARCHIVO_METADATOS).write_text(
        json.dumps(metadatos, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def cargar(carpeta: Path, huella: str) -> np.ndarray | None:
    """Carga la matriz guardada si existe y su huella coincide; en otro caso, ``None``."""
    ruta_vectores = carpeta / ARCHIVO_VECTORES
    ruta_metadatos = carpeta / ARCHIVO_METADATOS
    if not (ruta_vectores.exists() and ruta_metadatos.exists()):
        return None
    try:
        metadatos = json.loads(ruta_metadatos.read_text(encoding="utf-8"))
        if metadatos.get("huella") != huella:
            return None
        return np.load(ruta_vectores)
    except (OSError, ValueError):
        return None  # un archivo dañado se trata como ausente


def obtener_embeddings(
    cliente,
    cfg: Configuracion,
    fragmentos: list[Fragmento],
    carpeta_cache: Path,
    forzar: bool = False,
) -> tuple[np.ndarray, bool]:
    """Devuelve la matriz de embeddings y un indicador de si provino del caché.

    La fila ``i`` de la matriz corresponde al fragmento ``i`` de la lista.
    """
    huella = calcular_huella(fragmentos, cfg.deployment_embeddings)
    if not forzar:
        matriz = cargar(carpeta_cache, huella)
        if matriz is not None and matriz.shape[0] == len(fragmentos):
            return matriz, True

    matriz = generar_embeddings(cliente, cfg, [f.texto_indexable for f in fragmentos])
    guardar(carpeta_cache, fragmentos, matriz, huella)
    return matriz, False
