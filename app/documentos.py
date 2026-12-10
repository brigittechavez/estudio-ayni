"""Lectura de documentos TXT y Markdown con extracción de metadatos."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

EXTENSIONES_ADMITIDAS = (".md", ".txt")


@dataclass
class Documento:
    """Documento cargado en memoria junto con sus metadatos básicos."""

    nombre: str
    ruta: Path
    extension: str
    texto: str
    titulo: str
    encabezados: list[str] = field(default_factory=list)

    @property
    def n_caracteres(self) -> int:
        return len(self.texto)

    @property
    def n_palabras(self) -> int:
        return len(self.texto.split())

    @property
    def n_lineas(self) -> int:
        return len(self.texto.splitlines())


def extraer_encabezados(texto: str) -> list[str]:
    """Devuelve los encabezados Markdown (líneas que inician con '#').

    Se omiten las líneas contenidas en bloques de código delimitados por
    tres acentos graves, donde '#' suele indicar un comentario.
    """
    encabezados: list[str] = []
    dentro_de_codigo = False
    for linea in texto.splitlines():
        if linea.strip().startswith("```"):
            dentro_de_codigo = not dentro_de_codigo
            continue
        if not dentro_de_codigo and linea.startswith("#"):
            encabezados.append(linea.strip())
    return encabezados


def extraer_titulo(texto: str, encabezados: list[str], nombre: str) -> str:
    """Determina el título: primer encabezado, o primera línea no vacía en TXT."""
    if encabezados:
        return encabezados[0].lstrip("#").strip()
    for linea in texto.splitlines():
        if linea.strip():
            return linea.strip()
    return nombre


def leer_documento(ruta: Path) -> Documento:
    """Lee un archivo en UTF-8 y construye el objeto ``Documento``."""
    texto = ruta.read_text(encoding="utf-8-sig")
    encabezados = extraer_encabezados(texto) if ruta.suffix.lower() == ".md" else []
    return Documento(
        nombre=ruta.name,
        ruta=ruta,
        extension=ruta.suffix.lower(),
        texto=texto,
        titulo=extraer_titulo(texto, encabezados, ruta.name),
        encabezados=encabezados,
    )


def cargar_documentos(carpeta: Path) -> list[Documento]:
    """Carga todos los documentos admitidos de una carpeta, ordenados por nombre.

    Lanza ``FileNotFoundError`` si la carpeta no existe y ``ValueError`` si no
    contiene documentos admitidos.
    """
    if not carpeta.is_dir():
        raise FileNotFoundError(f"No existe la carpeta de documentos: {carpeta}")

    rutas = sorted(
        p for p in carpeta.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONES_ADMITIDAS
    )
    if not rutas:
        raise ValueError(f"La carpeta no contiene archivos {EXTENSIONES_ADMITIDAS}: {carpeta}")
    return [leer_documento(r) for r in rutas]
