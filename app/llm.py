"""Acceso al modelo de chat (texto y salida estructurada) y al de embeddings."""

from __future__ import annotations

import json
import time

import numpy as np
import openai

from configuracion import Configuracion

REINTENTOS = 3
ESPERA_BASE_SEGUNDOS = 2.0


class BloqueoDeContenido(Exception):
    """El filtro de contenido de Azure rechazó la solicitud (p. ej. intento de jailbreak)."""


def describir_error(exc: Exception) -> str:
    """Traduce las excepciones frecuentes de Azure a un diagnóstico accionable."""
    if isinstance(exc, openai.AuthenticationError):
        return "Autenticación rechazada. Verifique AZURE_OPENAI_API_KEY."
    if isinstance(exc, openai.NotFoundError):
        return (
            "Recurso no encontrado. Verifique que el nombre del deployment "
            "(no el del modelo) y el endpoint sean correctos."
        )
    if isinstance(exc, openai.APIConnectionError):
        return "No fue posible conectar con el endpoint. Verifique la URL y la red."
    if isinstance(exc, openai.RateLimitError):
        return "Se superó el límite de solicitudes. Espere unos segundos e intente de nuevo."
    return f"Error no clasificado ({type(exc).__name__}): {exc}"


def _con_reintentos(operacion):
    """Ejecuta una operación y reintenta ante límites de tasa o fallos de red."""
    for intento in range(REINTENTOS):
        try:
            return operacion()
        except (openai.RateLimitError, openai.APIConnectionError):
            if intento == REINTENTOS - 1:
                raise
            time.sleep(ESPERA_BASE_SEGUNDOS * (2 ** intento))


def _crear_respuesta(cliente, cfg: Configuracion, **argumentos):
    try:
        return _con_reintentos(
            lambda: cliente.chat.completions.create(model=cfg.deployment_chat, **argumentos)
        )
    except openai.BadRequestError as exc:
        if exc.code == "content_filter" or "content management policy" in str(exc):
            raise BloqueoDeContenido("Solicitud bloqueada por el filtro de contenido.") from exc
        raise


def consultar_chat(
    cliente,
    cfg: Configuracion,
    mensajes: list[dict],
    temperatura: float = 0.0,
) -> str:
    """Envía una conversación al modelo de chat y devuelve el texto de la respuesta."""
    respuesta = _crear_respuesta(
        cliente, cfg, messages=mensajes, temperature=temperatura, max_tokens=1500
    )
    eleccion = respuesta.choices[0]
    texto = eleccion.message.content or ""
    if eleccion.finish_reason == "length":
        texto += "\n\n(Respuesta incompleta por longitud: acote la consulta con más filtros.)"
    return texto


def consultar_estructurado(
    cliente, cfg: Configuracion, mensajes: list[dict], nombre: str, esquema: dict
) -> dict:
    """Pide al modelo un JSON que cumpla ``esquema`` (modo estricto).

    El esquema restringe la forma de la salida, pero no sustituye la validación
    del backend: los valores siguen siendo datos no confiables.
    """
    respuesta = _crear_respuesta(
        cliente,
        cfg,
        messages=mensajes,
        temperature=0.0,
        max_tokens=700,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": nombre, "strict": True, "schema": esquema},
        },
    )
    eleccion = respuesta.choices[0]
    if eleccion.finish_reason == "content_filter":
        raise BloqueoDeContenido("Respuesta bloqueada por el filtro de contenido.")
    try:
        return json.loads(eleccion.message.content or "")
    except json.JSONDecodeError as exc:
        raise ValueError("El modelo no devolvió un JSON válido.") from exc


def generar_embeddings(
    cliente,
    cfg: Configuracion,
    textos: list[str],
    tamano_lote: int = 64,
) -> np.ndarray:
    """Genera un embedding por texto y devuelve una matriz de forma (n, dimensión)."""
    if not cfg.deployment_embeddings:
        raise ValueError("No se configuró AZURE_OPENAI_EMBEDDING_DEPLOYMENT.")

    vectores: list[list[float]] = []
    for inicio in range(0, len(textos), tamano_lote):
        lote = textos[inicio : inicio + tamano_lote]
        respuesta = _con_reintentos(
            lambda lote=lote: cliente.embeddings.create(
                model=cfg.deployment_embeddings, input=lote
            )
        )
        ordenados = sorted(respuesta.data, key=lambda d: d.index)
        vectores.extend(d.embedding for d in ordenados)
    return np.array(vectores, dtype=np.float32)
