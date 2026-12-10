"""Configuración y cliente de Azure OpenAI. Las claves se leen del entorno o de .env.

Variables: AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_DEPLOYMENT,
AZURE_OPENAI_EMBEDDING_DEPLOYMENT y, opcionalmente, AZURE_OPENAI_API_VERSION.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

from openai import AzureOpenAI

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv es opcional
    load_dotenv = None

VERSION_API_POR_DEFECTO = "2024-10-21"


class ConfiguracionError(Exception):
    """Se produce cuando falta una variable de entorno obligatoria."""


@dataclass(frozen=True)
class Configuracion:
    """Parámetros de conexión. La clave se excluye de la representación textual."""

    endpoint: str
    api_key: str = field(repr=False)
    api_version: str
    deployment_chat: str
    deployment_embeddings: str


def preparar_consola() -> None:
    """Fuerza la codificación UTF-8 en la consola para mostrar tildes y eñes."""
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8")


def cargar_configuracion(requerir_embeddings: bool = False) -> Configuracion:
    """Lee la configuración desde variables de entorno o desde un archivo ``.env``.

    Las variables ya definidas en el entorno tienen prioridad sobre el archivo.
    Si falta alguna variable obligatoria, informa únicamente su nombre.
    """
    if load_dotenv is not None:
        load_dotenv(override=False)

    obligatorias = [
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_DEPLOYMENT",
    ]
    if requerir_embeddings:
        obligatorias.append("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")

    faltantes = [n for n in obligatorias if not os.environ.get(n)]
    if faltantes:
        raise ConfiguracionError(
            "Faltan variables de entorno: " + ", ".join(faltantes) + ". "
            "Ejecute py preparar_entorno.py y complete el archivo .env."
        )

    return Configuracion(
        endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
        api_version=os.environ.get("AZURE_OPENAI_API_VERSION", VERSION_API_POR_DEFECTO),
        deployment_chat=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        deployment_embeddings=os.environ.get("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", ""),
    )


def crear_cliente(cfg: Configuracion) -> AzureOpenAI:
    """Crea el cliente de Azure OpenAI a partir de la configuración."""
    return AzureOpenAI(
        azure_endpoint=cfg.endpoint,
        api_key=cfg.api_key,
        api_version=cfg.api_version,
    )
