"""Conexión a SQL Server con el usuario exclusivo del RAG.

La aplicación solo conoce las credenciales del usuario exclusivo del asistente. La contraseña de la
cuenta administradora no se lee en ningún módulo de Python. Además, antes de
usar la conexión se comprueba que la cuenta no tenga privilegios elevados: si
alguien configura ``sa`` por comodidad, la aplicación se niega a funcionar.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass, field

import pyodbc

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

from configuracion import ConfiguracionError

TIEMPO_CONEXION_SEGUNDOS = 5
TIEMPO_CONSULTA_SEGUNDOS = 8
CUENTAS_PROHIBIDAS = frozenset({"sa"})


@dataclass(frozen=True)
class ConfiguracionDB:
    servidor: str
    puerto: int
    base: str
    usuario: str
    contrasena: str = field(repr=False)
    driver: str = "ODBC Driver 18 for SQL Server"


def cargar_configuracion_db() -> ConfiguracionDB:
    if load_dotenv is not None:
        load_dotenv(override=False)
    obligatorias = ["RAG_DB_USUARIO", "RAG_DB_PASSWORD"]
    faltantes = [n for n in obligatorias if not os.environ.get(n)]
    if faltantes:
        raise ConfiguracionError(
            "Faltan variables de entorno: " + ", ".join(faltantes)
            + ". Ejecute py preparar_entorno.py."
        )
    usuario = os.environ["RAG_DB_USUARIO"]
    if usuario.lower() in CUENTAS_PROHIBIDAS:
        raise ConfiguracionError("El RAG no puede conectarse con la cuenta administradora.")
    return ConfiguracionDB(
        servidor=os.environ.get("RAG_DB_SERVIDOR", "127.0.0.1"),
        puerto=int(os.environ.get("RAG_DB_PUERTO", "14341")),
        base=os.environ.get("RAG_DB_NOMBRE", "NegocioRAG"),
        usuario=usuario,
        contrasena=os.environ["RAG_DB_PASSWORD"],
        driver=os.environ.get("RAG_DB_DRIVER", "ODBC Driver 18 for SQL Server"),
    )


def _escapar(valor: str) -> str:
    """Protege un valor de la cadena de conexión ODBC entre llaves."""
    return "{" + valor.replace("}", "}}") + "}"


def cadena_conexion(cfg: ConfiguracionDB) -> str:
    # TrustServerCertificate solo es aceptable porque el contenedor local usa un
    # certificado autofirmado. En un servidor real debe validarse el certificado.
    local = cfg.servidor in ("127.0.0.1", "localhost")
    return ";".join([
        f"DRIVER={_escapar(cfg.driver)}",
        f"SERVER={cfg.servidor},{cfg.puerto}",
        f"DATABASE={_escapar(cfg.base)}",
        f"UID={_escapar(cfg.usuario)}",
        f"PWD={_escapar(cfg.contrasena)}",
        "Encrypt=yes",
        f"TrustServerCertificate={'yes' if local else 'no'}",
        "APP=caso-rag-hibrido",
    ])


def verificar_minimo_privilegio(conexion) -> None:
    """Falla si la cuenta conectada es administradora o propietaria de la base."""
    fila = conexion.cursor().execute(
        "SELECT ISNULL(IS_SRVROLEMEMBER('sysadmin'), 0), ISNULL(IS_MEMBER('db_owner'), 0), "
        "ISNULL(IS_MEMBER('db_datareader'), 0), ISNULL(IS_MEMBER('db_datawriter'), 0)"
    ).fetchone()
    if any(fila):
        raise ConfiguracionError(
            "La cuenta del RAG tiene privilegios excesivos. Use el usuario exclusivo del asistente."
        )


@contextmanager
def conectar(cfg: ConfiguracionDB):
    """Abre una conexión verificada, con tiempo máximo por consulta."""
    conexion = pyodbc.connect(
        cadena_conexion(cfg), timeout=TIEMPO_CONEXION_SEGUNDOS, autocommit=True
    )
    try:
        conexion.timeout = TIEMPO_CONSULTA_SEGUNDOS
        verificar_minimo_privilegio(conexion)
        yield conexion
    finally:
        conexion.close()
