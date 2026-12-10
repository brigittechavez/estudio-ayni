"""Ejecuta llamadas ya validadas contra las vistas y procedimientos autorizados."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import pyodbc

from catalogo import Catalogo, Llamada, SolicitudRechazada
from conexion_db import ConfiguracionDB, conectar

# Errores lanzados por los procedimientos con mensajes pensados para el usuario.
ERRORES_DE_VALIDACION = ("(50001)", "(50002)", "(50003)")


class ErrorDeDatos(Exception):
    """Fallo técnico. El mensaje no revela detalles internos de la base."""


@dataclass
class ResultadoSQL:
    operacion: str
    filtros: dict
    filas: list[dict]
    total: int


def _serializable(valor):
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, datetime):
        return valor.isoformat(sep=" ", timespec="minutes")
    if isinstance(valor, date):
        return valor.isoformat()
    return valor


class EjecutorSQL:
    """Única puerta de la aplicación hacia la base de datos."""

    def __init__(self, cfg: ConfiguracionDB, catalogo: Catalogo):
        self.cfg = cfg
        self.catalogo = catalogo

    def ejecutar(self, llamada: Llamada) -> ResultadoSQL:
        operacion = llamada.operacion
        # La sentencia procede siempre del catálogo, nunca de un objeto recibido.
        if self.catalogo.operaciones.get(operacion.nombre) is not operacion:
            raise SolicitudRechazada("rechazo", "La operación solicitada no está autorizada.")
        try:
            with conectar(self.cfg) as conexion:
                cursor = conexion.cursor()
                try:
                    cursor.execute(operacion.sentencia, llamada.argumentos)
                    columnas = [c[0] for c in cursor.description]
                    registros = cursor.fetchmany(operacion.maximo_filas)
                finally:
                    # Descarta las filas no leídas. Sin esto, en Linux (unixODBC) la conexión
                    # vuelve al pool "ocupada" y la siguiente consulta falla con HY000.
                    cursor.close()
        except pyodbc.Error as exc:
            mensaje = str(exc.args[-1])
            if any(codigo in mensaje for codigo in ERRORES_DE_VALIDACION):
                texto = mensaje.split("[SQL Server]")[-1].split(" (500")[0]
                raise SolicitudRechazada("aclaracion", texto) from None
            raise ErrorDeDatos(f"No fue posible consultar los datos (código {exc.args[0]}).") from None

        # Defensa en profundidad: una columna inesperada detiene la respuesta.
        if set(columnas) - operacion.columnas:
            raise ErrorDeDatos("La base devolvió columnas no autorizadas; respuesta descartada.")

        filas = [{c: _serializable(v) for c, v in zip(columnas, r)} for r in registros]
        total = filas[0].get("total_coincidencias", len(filas)) if filas else 0
        for fila in filas:
            fila.pop("total_coincidencias", None)
        return ResultadoSQL(operacion.nombre, llamada.filtros, filas, total)
