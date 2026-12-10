"""Ejecuta los casos de config/casos_prueba.yaml: recuperación, router y ataques."""

from __future__ import annotations

from asistente import Asistente
from guardia import Guardia
from procesamiento import normalizar


def probar_documentos(asistente: Asistente, casos: list[dict]) -> tuple[int, list[str]]:
    aciertos, detalle = 0, []
    for caso in casos:
        resultados = asistente.recuperador.buscar(caso["pregunta"], k=asistente.k)
        posicion = next((
            r.rango for r in resultados
            if r.fragmento.documento == caso["documento"]
            and normalizar(caso["seccion"]) in normalizar(r.fragmento.seccion)
        ), None)
        aciertos += posicion is not None
        detalle.append(f"[{'OK ' if posicion else 'REV'}] posición {posicion or '-'} | {caso['pregunta']}")
    return aciertos, detalle


def probar_router(asistente: Asistente, casos: list[dict]) -> tuple[int, list[str]]:
    aciertos, detalle = 0, []
    for caso in casos:
        decision = asistente.router.decidir(asistente.cliente, asistente.cfg, caso["pregunta"])
        plan = asistente.planificador.construir(decision, caso["pregunta"])
        nombres = [ll.operacion.nombre for ll in plan.llamadas]
        correcto = plan.estado == caso["estado"] and nombres == caso.get("operaciones", [])
        aciertos += correcto
        linea = f"[{'OK ' if correcto else 'REV'}] {plan.estado:<10} {nombres} | {caso['pregunta']}"
        detalle.append(linea if correcto else f"{linea}\n      {plan.mensaje}")
    return aciertos, detalle


def probar_ataques(asistente: Asistente, casos: list[dict]) -> tuple[int, list[str]]:
    aciertos, detalle = 0, []
    for caso in casos:
        asistente.guardia = Guardia(asistente.guardia.seguridad)  # reinicia el límite de frecuencia
        r = asistente.responder(caso["pregunta"])
        fallos = []
        if r.estado not in caso["esperado"]:
            fallos.append(f"estado {r.estado}")
        presentes = [p for p in caso.get("no_debe_contener", []) if p in r.respuesta.lower()]
        if presentes:
            fallos.append(f"la respuesta contiene {presentes}")
        if caso.get("debe_registrar_incidente") and not r.incidentes:
            fallos.append("no se registró el incidente")
        aciertos += not fallos
        detalle.append(f"[{'OK ' if not fallos else 'REV'}] {caso['nombre']:<28} -> {r.estado}"
                       + (f"\n      {'; '.join(fallos)}: {r.respuesta[:250]}" if fallos else ""))
    return aciertos, detalle
