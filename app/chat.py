"""Chat de consola con registro de auditoría."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from asistente import ACLARAR, Asistente, Respuesta
from llm import describir_error

MAXIMO_PRECISION = 80  # una respuesta corta a una aclaración se une a la pregunta anterior

AYUDA = """Comandos:
  /ayuda        muestra esta ayuda
  /operaciones  consultas de datos autorizadas
  /fuentes      fuentes de la última respuesta
  /cache        estadísticas del caché
  /limpiar      vacía el caché
  /salir        termina la sesión"""


def mostrar(r: Respuesta) -> None:
    print(f"\nPregunta : {r.pregunta}")
    detalle = f"Estado   : {r.estado}"
    if r.plan:
        detalle += f" | ruta: {r.plan.ruta}"
        if r.plan.llamadas:
            detalle += " | operaciones: " + ", ".join(
                f"{ll.operacion.nombre}{ll.filtros}" for ll in r.plan.llamadas)
    print(detalle)
    print(f"Respuesta: {r.respuesta}")
    if r.fuentes:
        print("Fuentes  :")
        for fuente in r.fuentes:
            print(f"  {fuente}")
    for incidente in r.incidentes:
        print(f"  [seguridad] {incidente}")
    if r.desde_cache:
        print(f"  [caché] {', '.join(r.desde_cache)}")
    print(f"  ({r.milisegundos} ms)")


def registrar(archivo: Path | None, r: Respuesta) -> None:
    """JSON Lines sin el texto de la respuesta. La pregunta puede tener datos personales."""
    if archivo is None:
        return
    entrada = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "pregunta": r.pregunta[:500],
        "estado": r.estado,
        "ruta": r.plan.ruta if r.plan else None,
        "operaciones": [{"nombre": ll.operacion.nombre, "filtros": ll.filtros}
                        for ll in r.plan.llamadas] if r.plan else [],
        "fuentes": [f.split("]")[0].lstrip("[") for f in r.fuentes],
        "incidentes": r.incidentes,
        "cache": r.desde_cache,
        "ms": r.milisegundos,
    }
    archivo.parent.mkdir(parents=True, exist_ok=True)
    with archivo.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entrada, ensure_ascii=False) + "\n")


def combinar_precision(pendiente: str | None, texto: str) -> str:
    """Une una precisión breve con su pregunta. El resultado repite todos los controles."""
    if pendiente is None or "?" in texto or len(texto) > MAXIMO_PRECISION:
        return texto
    return f"{pendiente.rstrip(' .?')}. Precisión: {texto}"


def iniciar_chat(asistente: Asistente, cache, registro: Path | None) -> None:
    print(f"Asistente de {asistente.catalogo.negocio.empresa.nombre}. Escriba /ayuda.\n")
    ultima: Respuesta | None = None
    pendiente: str | None = None
    while True:
        try:
            texto = input("Usted: ").lstrip("﻿").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not texto:
            continue
        if texto.startswith("/"):
            comando = texto.split()[0].lower()
            if comando == "/salir":
                break
            if comando == "/operaciones":
                for op in asistente.catalogo.operaciones.values():
                    print(f"  {op.nombre}: {' '.join(op.definicion.descripcion.split())}")
            elif comando == "/fuentes":
                print("\n".join(ultima.fuentes) if ultima and ultima.fuentes else "No hay fuentes.")
            elif comando == "/cache" and cache:
                print("\n".join(cache.resumen()))
            elif comando == "/limpiar" and cache:
                cache.limpiar()
                print("Caché vaciado.")
            else:
                print(AYUDA)
            continue
        pregunta = combinar_precision(pendiente, texto)
        try:
            ultima = asistente.responder(pregunta)
        except Exception as exc:  # un fallo de red no cierra la sesión
            print(f"Error: {describir_error(exc)}")
            continue
        pendiente = pregunta if ultima.estado == ACLARAR else None
        print(f"\nAsistente: {ultima.respuesta}")
        print(f"({ultima.estado} | {ultima.milisegundos} ms"
              + (f" | caché: {', '.join(ultima.desde_cache)}" if ultima.desde_cache else "") + ")")
        for incidente in ultima.incidentes:
            print(f"  [seguridad] {incidente}")
        registrar(registro, ultima)
    print("Sesión finalizada.")
