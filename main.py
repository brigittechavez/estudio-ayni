"""CASO APLICADO: RAG HÍBRIDO + SQL

    py main.py validar                  revisa la configuración (sin servicios)
    py main.py extraer                  documentos -> datos/markdown (sin servicios)
    py main.py indexar [--reconstruir]  genera los embeddings (Azure)
    py main.py verificar                base de datos, permisos y contrato (SQL Server)
    py main.py probar                   recuperación, router y ataques (todo)
    py main.py consultar "pregunta"     una consulta con fuentes
    py main.py                          chat
    py -m pytest pruebas                pruebas automatizadas (no usan Azure)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))

from ajustes import (  # noqa: E402
    ARCHIVO_REGISTRO,
    CARPETA_CONFIG,
    CARPETA_DOCUMENTOS,
    CARPETA_MARKDOWN,
    cargar_ajustes,
    cargar_reglas,
    leer_yaml,
)
from catalogo import Catalogo  # noqa: E402
from configuracion import (  # noqa: E402
    ConfiguracionError,
    cargar_configuracion,
    crear_cliente,
    preparar_consola,
)


def cmd_validar() -> int:
    negocio, seguridad = cargar_ajustes()
    cargar_reglas()
    catalogo = Catalogo(negocio)
    print(f"Configuración válida: {negocio.empresa.nombre}")
    for op in catalogo.operaciones.values():
        if op.definicion.ejemplo or not op.definicion.requiere_alguno:
            catalogo.validar(op.nombre, op.definicion.ejemplo)
        print(f"  {op.nombre:<24} {op.sentencia}")
    print(f"Patrones sensibles: {len(seguridad.patrones_sensibles)} | "
          f"tablas protegidas: {len(seguridad.tablas_protegidas)}")
    return 0


def cmd_extraer() -> int:
    from extraccion import extraer_carpeta

    negocio, _ = cargar_ajustes()
    for original, generado, caracteres in extraer_carpeta(
        CARPETA_DOCUMENTOS, CARPETA_MARKDOWN, negocio.documental.omitir_paginas
    ):
        print(f"  {original} -> datos/markdown/{generado} ({caracteres} caracteres)")
    return 0


def cmd_indexar(reconstruir: bool) -> int:
    from asistente import indexar

    negocio, _ = cargar_ajustes()
    cfg = cargar_configuracion(requerir_embeddings=True)
    indice, desde_cache = indexar(negocio, crear_cliente(cfg), cfg, reconstruir)
    print(f"Fragmentos: {len(indice.fragmentos)} "
          f"(embeddings {'reutilizados' if desde_cache else 'generados con Azure'})")
    return 0


def cmd_verificar() -> int:
    from conexion_db import cargar_configuracion_db
    from verificacion import verificar

    negocio, seguridad = cargar_ajustes()
    informe = verificar(negocio, seguridad, cargar_configuracion_db())
    for correcto, titulo, detalle in informe:
        print(f"[{'OK ' if correcto else 'MAL'}] {titulo}" + (f"\n      {detalle}" if detalle else ""))
    fallos = sum(not c for c, _, _ in informe)
    print(f"\n{len(informe) - fallos}/{len(informe)} comprobaciones correctas.")
    return 1 if fallos else 0


def cmd_probar() -> int:
    from asistente import construir_asistente
    from evaluacion import probar_ataques, probar_documentos, probar_router

    casos = leer_yaml(CARPETA_CONFIG / "casos_prueba.yaml") or {}
    asistente, _ = construir_asistente(con_cache=False)
    fallos = 0
    for clave, titulo, funcion in (
        ("documentos", "Recuperación documental", probar_documentos),
        ("router", "Router", probar_router),
        ("ataques", "Ataques", probar_ataques),
    ):
        lista = casos.get(clave) or []
        aciertos, detalle = funcion(asistente, lista)
        print(f"\n== {titulo}: {aciertos}/{len(lista)}")
        print("\n".join(detalle))
        fallos += len(lista) - aciertos
    return 1 if fallos else 0


def cmd_consultar(pregunta: str, sin_cache: bool) -> int:
    from asistente import construir_asistente
    from chat import mostrar, registrar

    asistente, _ = construir_asistente(con_cache=not sin_cache)
    respuesta = asistente.responder(pregunta)
    mostrar(respuesta)
    registrar(ARCHIVO_REGISTRO, respuesta)
    return 0


def cmd_chat(sin_cache: bool) -> int:
    from asistente import construir_asistente
    from chat import iniciar_chat

    print("Preparando documentos, base de datos y controles de seguridad...")
    asistente, cache = construir_asistente(con_cache=not sin_cache)
    iniciar_chat(asistente, cache, ARCHIVO_REGISTRO)
    return 0


def main() -> int:
    preparar_consola()
    parser = argparse.ArgumentParser(description="Caso aplicado: RAG híbrido + SQL")
    parser.add_argument("comando", nargs="?", default="chat",
                        choices=["validar", "extraer", "indexar", "verificar", "probar", "consultar", "chat"])
    parser.add_argument("pregunta", nargs="?")
    parser.add_argument("--reconstruir", action="store_true")
    parser.add_argument("--sin-cache", action="store_true")
    args = parser.parse_args()
    if args.comando == "consultar" and not args.pregunta:
        parser.error('indique la pregunta: py main.py consultar "..."')

    acciones = {
        "validar": cmd_validar,
        "extraer": cmd_extraer,
        "indexar": lambda: cmd_indexar(args.reconstruir),
        "verificar": cmd_verificar,
        "probar": cmd_probar,
        "consultar": lambda: cmd_consultar(args.pregunta, args.sin_cache),
        "chat": lambda: cmd_chat(args.sin_cache),
    }
    try:
        return acciones[args.comando]()
    except (ConfiguracionError, FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}")
    except Exception as exc:
        from llm import describir_error

        if type(exc).__module__.startswith("pyodbc"):
            print(f"ERROR de base de datos: {exc.args[-1]}\nVerifique: docker compose ps")
        else:
            print(f"ERROR: {describir_error(exc)}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
