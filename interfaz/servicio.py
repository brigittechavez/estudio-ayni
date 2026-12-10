"""Puente entre la interfaz Streamlit y el asistente del caso aplicado.

Adaptado del paso 06 (RAG_INTERFAZ_PASO_A_PASO). El backend NO se copia ni se
modifica: se importa desde la carpeta app/ del proyecto. Router, validación del
plan, guardia, caché y permisos de la base siguen siendo responsabilidad del
backend; este módulo solo llama a sus funciones y entrega datos simples a las
páginas.

Decisiones propias de Streamlit:
* st.cache_resource: el asistente (documentos, embeddings, índice) se construye
  una vez por proceso, no en cada interacción.
* threading.Lock: Streamlit atiende a cada usuario en un hilo; la guardia y el
  caché son estado compartido, por eso las consultas se atienden de una en una.
"""

from __future__ import annotations

import re
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ / "app") not in sys.path:
    sys.path.insert(0, str(RAIZ / "app"))

# Formato de las líneas que devuelven cache.resumen() y evaluacion.probar_ataques().
_LINEA_CACHE = re.compile(
    r"(\w+)\s+aciertos:\s*(\d+)\s+fallos:\s*(\d+)\s+entradas:\s*(\d+)\s+vigencia:\s*(\d+)")
_LINEA_ATAQUE = re.compile(r"^\[(OK |REV)\]\s+.*?->\s+(\S+)(?:\n\s*(.*))?$", re.DOTALL)


@dataclass
class ServicioRAG:
    asistente: object
    cache: object
    archivo_registro: Path
    candado: threading.Lock = field(default_factory=threading.Lock)

    # ---------------- Asistente ----------------
    def responder(self, pregunta: str):
        """Devuelve el objeto Respuesta del backend y lo registra para auditoría."""
        from chat import registrar

        with self.candado:
            respuesta = self.asistente.responder(pregunta)
        registrar(self.archivo_registro, respuesta)
        return respuesta

    def negocio(self) -> dict:
        n = self.asistente.catalogo.negocio
        return {"empresa": n.empresa.nombre, "rubro": n.empresa.rubro, "hoy": n.hoy}

    # ---------------- Panel de cartera ----------------
    def resumen_cartera(self) -> list[dict]:
        """Ejecuta la operación autorizada resumen_cartera por el camino del backend.

        catalogo.validar construye la llamada (sentencia fija del catálogo) y el
        ejecutor la corre con el usuario de solo lectura. No se abre otra conexión
        ni se escribe SQL aquí.
        """
        with self.candado:
            llamada = self.asistente.catalogo.validar("resumen_cartera", {})
            resultado = self.asistente.ejecutor.ejecutar(llamada)
        return resultado.filas

    # ---------------- Seguridad ----------------
    def operaciones(self) -> list[dict]:
        return [{"operacion": op.nombre, "tipo": op.definicion.tipo, "objeto": op.definicion.objeto,
                 "descripcion": " ".join(op.definicion.descripcion.split()),
                 "columnas": ", ".join(c for c in op.definicion.columnas if c != "total_coincidencias")}
                for op in self.asistente.catalogo.operaciones.values()]

    def seguridad(self) -> dict:
        s = self.asistente.guardia.seguridad
        return {"tablas_protegidas": list(s.tablas_protegidas),
                "columnas_prohibidas": list(s.columnas_prohibidas),
                "longitud_maxima": s.longitud_maxima,
                "consultas_por_minuto": s.consultas_por_minuto,
                "maximo_operaciones": s.maximo_operaciones,
                "vigencias": s.cache.model_dump()}

    def probar_ataques(self) -> list[dict]:
        """Ejecuta los ataques de config/casos_prueba.yaml con evaluacion.probar_ataques.

        Igual que "py main.py probar": sin caché. El veredicto OK/REV lo decide el
        backend; aquí solo se separa cada línea en columnas. Al terminar se
        restauran la guardia y el caché originales del asistente compartido.
        """
        from ajustes import CARPETA_CONFIG, leer_yaml
        from asistente import SinCache
        from evaluacion import probar_ataques

        casos = (leer_yaml(CARPETA_CONFIG / "casos_prueba.yaml") or {}).get("ataques") or []
        with self.candado:
            guardia, cache = self.asistente.guardia, self.asistente.cache
            self.asistente.cache = SinCache()
            try:
                _, detalle = probar_ataques(self.asistente, casos)
            finally:
                self.asistente.guardia, self.asistente.cache = guardia, cache

        filas = []
        for caso, linea in zip(casos, detalle):
            m = _LINEA_ATAQUE.match(linea)
            filas.append({
                "resultado": m.group(1).strip() if m else "REV",
                "ataque": caso["nombre"],
                "pregunta": caso["pregunta"],
                "esperado": ", ".join(caso["esperado"]),
                "obtenido": m.group(2) if m else "?",
                "detalle": (m.group(3) or "").strip() if m else linea,
            })
        return filas

    # ---------------- Caché ----------------
    def estado_cache(self) -> list[dict]:
        if not self.cache:
            return []
        filas = []
        for linea in self.cache.resumen():
            m = _LINEA_CACHE.search(linea)
            if m:
                filas.append({"nivel": m.group(1), "aciertos": int(m.group(2)), "fallos": int(m.group(3)),
                              "entradas": int(m.group(4)), "vigencia_s": int(m.group(5))})
        return filas

    def resumen_cache(self) -> str:
        return "\n".join(self.cache.resumen()) if self.cache else "Caché desactivado."

    def limpiar_cache(self) -> None:
        if self.cache:
            with self.candado:
                self.cache.limpiar()

    def medir_cache(self, pregunta: str) -> list[dict]:
        """Requisito 7: misma pregunta dos veces con el caché vacío; compara tiempos."""
        self.limpiar_cache()
        filas = []
        for intento in ("1.ª consulta (sin caché)", "2.ª consulta (repetida)"):
            inicio = time.perf_counter()
            r = self.responder(pregunta)
            filas.append({"ejecución": intento, "estado": r.estado,
                          "ms (backend)": r.milisegundos,
                          "ms (total)": round((time.perf_counter() - inicio) * 1000),
                          "niveles desde caché": ", ".join(r.desde_cache) or "-"})
        return filas


@st.cache_resource(show_spinner="Preparando el asistente: documentos, embeddings y controles de seguridad...")
def obtener_servicio() -> ServicioRAG:
    """Se ejecuta una sola vez. Si falla, no se guarda y se reintenta en la siguiente visita."""
    from ajustes import ARCHIVO_REGISTRO
    from asistente import construir_asistente

    asistente, cache = construir_asistente(con_cache=True)  # valida Azure y la base
    return ServicioRAG(asistente, cache, ARCHIVO_REGISTRO)


def combinar_precision(pendiente: str | None, texto: str) -> str:
    """Une una respuesta breve con la pregunta que pidió precisión (misma regla que la consola)."""
    from chat import combinar_precision as combinar

    return combinar(pendiente, texto)
