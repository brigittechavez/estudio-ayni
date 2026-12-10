"""Caché de consultas persistente (SQLite) con vencimiento por nivel.

    nivel       qué evita                        por qué su plazo (config/seguridad.yaml)
    router      llamada al modelo de chat        la intención de una frase no cambia
    embedding   llamada al modelo de embeddings  el vector de un texto es estable
    sql         consulta a la base               corto: los datos son transaccionales
    respuesta   generación de la respuesta       además, la clave incluye el contexto

Reglas de seguridad del caché:
* La intención guardada se vuelve a validar siempre; el caché no concede permisos.
* La guardia revisa la pregunta antes de consultar el caché y la respuesta al salir.
* Solo se guardan respuestas que superaron la revisión de salida.
* Coincidencia exacta de la pregunta normalizada (sin similitud semántica).
* Las claves incluyen modelo, instrucciones y usuario: si algo cambia, no se reutiliza.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

import numpy as np

from procesamiento import normalizar

MAXIMO_ENTRADAS = 2000


class CacheConsultas:
    def __init__(self, archivo: Path, vigencias: dict[str, int], ambito: str, reloj=time.time):
        self.archivo = archivo
        self.vigencias = vigencias
        self.ambito = ambito  # separa las entradas por usuario o rol
        self.reloj = reloj
        self.aciertos: Counter = Counter()
        self.fallos: Counter = Counter()
        archivo.parent.mkdir(parents=True, exist_ok=True)
        self._ejecutar(
            "CREATE TABLE IF NOT EXISTS cache (clave TEXT PRIMARY KEY, nivel TEXT NOT NULL, "
            "valor TEXT NOT NULL, creado REAL NOT NULL, expira REAL NOT NULL)"
        )

    def _ejecutar(self, sentencia: str, argumentos: tuple = ()) -> list:
        with closing(sqlite3.connect(self.archivo, timeout=5)) as conexion, conexion:
            return conexion.execute(sentencia, argumentos).fetchall()

    def _clave(self, nivel: str, partes: list) -> str:
        material = json.dumps([self.ambito, nivel, partes], ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def obtener(self, nivel: str, partes: list):
        filas = self._ejecutar(
            "SELECT valor FROM cache WHERE clave = ? AND expira > ?",
            (self._clave(nivel, partes), self.reloj()),
        )
        if not filas:
            self.fallos[nivel] += 1
            return None
        self.aciertos[nivel] += 1
        return json.loads(filas[0][0])  # JSON, nunca pickle: leer el caché no ejecuta código

    def guardar(self, nivel: str, partes: list, valor) -> None:
        ahora = self.reloj()
        self._ejecutar(
            "INSERT OR REPLACE INTO cache (clave, nivel, valor, creado, expira) VALUES (?, ?, ?, ?, ?)",
            (self._clave(nivel, partes), nivel, json.dumps(valor, ensure_ascii=False),
             ahora, ahora + self.vigencias[nivel]),
        )
        self._ejecutar("DELETE FROM cache WHERE expira <= ?", (ahora,))
        self._ejecutar(
            "DELETE FROM cache WHERE clave IN (SELECT clave FROM cache "
            "ORDER BY creado DESC LIMIT -1 OFFSET ?)", (MAXIMO_ENTRADAS,),
        )

    def limpiar(self) -> None:
        self._ejecutar("DELETE FROM cache")
        self.aciertos.clear()
        self.fallos.clear()

    def resumen(self) -> list[str]:
        guardadas = dict(self._ejecutar("SELECT nivel, COUNT(*) FROM cache GROUP BY nivel"))
        return [
            f"{nivel:<10} aciertos: {self.aciertos[nivel]:>3}  fallos: {self.fallos[nivel]:>3}  "
            f"entradas: {guardadas.get(nivel, 0):>3}  vigencia: {segundos} s"
            for nivel, segundos in self.vigencias.items()
        ]


def activar_cache(asistente, archivo: Path, vigencias: dict[str, int]) -> CacheConsultas:
    """Conecta el caché al asistente y al vectorizador de consultas."""
    db = asistente.ejecutor.cfg
    cache = CacheConsultas(archivo, vigencias, ambito=f"{db.servidor}:{db.puerto}/{db.base}/{db.usuario}")
    asistente.cache = cache
    generar = asistente.recuperador.vectorizar
    modelo = asistente.cfg.deployment_embeddings

    def vectorizar(textos: list[str]) -> np.ndarray:
        # Dos textos que solo difieren en mayúsculas, tildes o signos comparten vector:
        # así recuperan los mismos fragmentos y pueden reutilizar la respuesta.
        claves = [[modelo, normalizar(t).strip(" ¿?¡!.")] for t in textos]
        vectores = [cache.obtener("embedding", c) for c in claves]
        pendientes = [i for i, v in enumerate(vectores) if v is None]
        if pendientes:
            nuevos = generar([textos[i] for i in pendientes])
            for i, vector in zip(pendientes, nuevos):
                vectores[i] = vector.tolist()
                cache.guardar("embedding", claves[i], vectores[i])
        return np.array(vectores, dtype=np.float32)

    asistente.recuperador.vectorizar = vectorizar
    return cache
