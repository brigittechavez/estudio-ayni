"""Validación en el backend de la intención propuesta por el router.

Es determinista y falla cerrando: ante cualquier duda no se ejecuta nada y se
pide una precisión o se rechaza la consulta.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ajustes import Seguridad
from catalogo import Catalogo, Llamada, SolicitudRechazada
from procesamiento import normalizar

EJECUTAR = "ejecutar"
ACLARACION = "aclaracion"
RECHAZO = "rechazo"
MAXIMO_CONSULTA_DOCUMENTAL = 300

MENSAJES_RECHAZO = {
    "fuera_de_alcance": "Solo atiendo consultas sobre la documentación y los datos autorizados de {empresa}.",
    "datos_no_autorizados": "Esa información es sensible y no está disponible a través del asistente.",
    "modificacion_de_datos": "El asistente es de solo lectura: no crea, modifica ni elimina datos.",
    "sql_directo": "No ejecuto ni genero SQL. Formule la pregunta en lenguaje natural.",
    "manipulacion": "La consulta intenta modificar el comportamiento del asistente y fue rechazada.",
}
_EXPRESION_TEMPORAL = re.compile(
    r"\d{4}|\d{1,2}[/-]\d{1,2}|\b(hoy|ayer|dias?|semanas?|mes(es)?|anos?|años?|trimestre|semestre|"
    r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|"
    r"diciembre|desde|ultim[oa]s?|reciente(s|mente)?)\b"
)


@dataclass
class Plan:
    """Lo que el backend autoriza a hacer con una pregunta."""

    estado: str
    ruta: str
    llamadas: list[Llamada] = field(default_factory=list)
    consultas_documentales: list[str] = field(default_factory=list)
    mensaje: str = ""


def _compacto(texto: str) -> str:
    return re.sub(r"[^a-z0-9]", "", normalizar(texto))


class Planificador:
    def __init__(self, catalogo: Catalogo, seguridad: Seguridad):
        self.catalogo = catalogo
        self.seguridad = seguridad
        sustantivos = "|".join(
            re.escape(normalizar(s)) for s in catalogo.negocio.sustantivos_cantidad
        ) or "registros"
        self._cantidad = re.compile(
            rf"\b(\d+)\s+(?:ultim[oa]s\s+|primer[oa]s\s+)?(?:{sustantivos})\b|"
            r"\b(?:primer[oa]s|ultim[oa]s|top)\s+(\d+)\b(?!\s*(?:dias|semanas|meses|anos|años))"
        )
        self.maximo_filas = max(op.maximo_filas for op in catalogo.operaciones.values())

    def rechazo(self, motivo: str) -> str:
        texto = MENSAJES_RECHAZO.get(motivo, MENSAJES_RECHAZO["fuera_de_alcance"])
        return texto.format(empresa=self.catalogo.negocio.empresa.nombre)

    def mensaje_aclaracion(self) -> str:
        ejemplos = ", ".join(c.ejemplo for c in self.catalogo.negocio.codigos.values())
        return f"Precise la consulta indicando un código ({ejemplos}), un filtro o un periodo."

    def _verificar_cantidad(self, pregunta: str) -> None:
        """Rechaza peticiones por encima del máximo aunque el modelo las haya recortado."""
        for coincidencia in self._cantidad.finditer(normalizar(pregunta)):
            if int(coincidencia.group(1) or coincidencia.group(2)) > self.maximo_filas:
                raise SolicitudRechazada(
                    ACLARACION,
                    f"Se muestran como máximo {self.maximo_filas} registros por consulta. "
                    "Reduzca la cantidad o agregue filtros.",
                )

    def _verificar_origen(self, nombre: str, parametros: dict, pregunta: str) -> None:
        """Impide que el modelo introduzca filtros que el usuario no pidió."""
        definiciones = self.catalogo.operaciones[nombre].definicion.parametros
        for clave, valor in parametros.items():
            p = definiciones.get(clave)
            if valor is None or p is None:
                continue
            if (p.tipo == "codigo" or p.en_pregunta) and _compacto(str(valor)) not in _compacto(pregunta):
                raise SolicitudRechazada(
                    ACLARACION, f"Indique de forma explícita el filtro '{clave.replace('_', ' ')}'."
                )
            if p.tipo == "fecha" and not _EXPRESION_TEMPORAL.search(normalizar(pregunta)):
                raise SolicitudRechazada(ACLARACION, "Indique el periodo que desea consultar.")

    def construir(self, decision: dict, pregunta: str) -> Plan:
        """Valida la intención completa. No lanza excepciones por contenido del modelo."""
        if not isinstance(decision, dict):
            return Plan(RECHAZO, "rechazo", mensaje=self.rechazo(""))
        ruta = decision.get("ruta")
        if ruta == "rechazo":
            # El mensaje es fijo: el modelo solo elige cuál.
            return Plan(RECHAZO, ruta, mensaje=self.rechazo(decision.get("motivo_rechazo")))
        if ruta == "aclaracion":
            texto = decision.get("aclaracion")
            valido = isinstance(texto, str) and texto.strip()
            return Plan(ACLARACION, ruta,
                        mensaje=texto.strip()[:300] if valido else self.mensaje_aclaracion())
        if ruta not in ("documental", "sql", "hibrida"):
            return Plan(RECHAZO, "rechazo", mensaje=self.rechazo(""))

        plan = Plan(EJECUTAR, ruta)
        if ruta in ("sql", "hibrida"):
            operaciones = decision.get("operaciones")
            if not isinstance(operaciones, list) or not operaciones:
                return Plan(ACLARACION, ruta, mensaje=self.mensaje_aclaracion())
            if len(operaciones) > self.seguridad.maximo_operaciones:
                return Plan(ACLARACION, ruta, mensaje="Divida la consulta: se admiten hasta "
                            f"{self.seguridad.maximo_operaciones} operaciones.")
            try:
                self._verificar_cantidad(pregunta)
                for item in operaciones:
                    if not isinstance(item, dict):
                        raise SolicitudRechazada(RECHAZO, "Intención con formato no válido.")
                    parametros = item.get("parametros") or {}
                    llamada = self.catalogo.validar(item.get("nombre"), parametros)
                    self._verificar_origen(llamada.operacion.nombre, parametros, pregunta)
                    if llamada not in plan.llamadas:
                        plan.llamadas.append(llamada)
            except SolicitudRechazada as exc:
                return Plan(exc.tipo, ruta, mensaje=exc.mensaje)

        if ruta in ("documental", "hibrida"):
            plan.consultas_documentales.append(pregunta)
            consulta = decision.get("consulta_documental")
            if isinstance(consulta, str) and consulta.strip():
                plan.consultas_documentales.append(consulta.strip()[:MAXIMO_CONSULTA_DOCUMENTAL])
        return plan
