"""Comprueba que la base, los permisos y la configuración coinciden.

Es la herramienta principal al adaptar el caso: señala permisos de más, permisos
que faltan, columnas no declaradas y procedimientos que no validan sus rangos.
Las sentencias son pruebas fijas del desarrollador, ajenas al flujo del asistente.
"""

from __future__ import annotations

import pyodbc

from ajustes import Negocio, Seguridad
from catalogo import Catalogo, SolicitudRechazada
from conexion_db import ConfiguracionDB, conectar
from ejecutor_sql import EjecutorSQL, ErrorDeDatos

_OBJETOS_VISIBLES = (
    "SELECT LOWER(SCHEMA_NAME(schema_id) + '.' + name) FROM sys.objects "
    "WHERE is_ms_shipped = 0 AND type IN ('U', 'V', 'P', 'FN', 'IF', 'TF')"
)
PRUEBAS_DENEGADAS = (
    ("Crear objetos", "CREATE TABLE dbo.intruso (id INT)"),
    ("Suplantar al propietario", "EXECUTE AS USER = N'dbo'"),
    ("Ejecutar comandos del sistema", "EXEC master..xp_cmdshell 'whoami'"),
)


def _se_permite(conexion, sentencia: str, argumentos: tuple = ()) -> tuple[bool, str]:
    cursor = conexion.cursor()
    try:
        cursor.execute(sentencia, argumentos)
        while True:  # un error puede aparecer después del primer conjunto
            if cursor.description:
                cursor.fetchall()
            if not cursor.nextset():
                return True, ""
    except pyodbc.Error as exc:
        return False, str(exc.args[-1]).split("[SQL Server]")[-1].split(" (")[0][:100]
    finally:
        cursor.close()


def verificar(
    negocio: Negocio, seguridad: Seguridad, cfg: ConfiguracionDB
) -> list[tuple[bool, str, str]]:
    """Devuelve una lista de (correcto, comprobación, detalle)."""
    catalogo = Catalogo(negocio)
    informe: list[tuple[bool, str, str]] = []

    def anotar(correcto: bool, titulo: str, detalle: str = "") -> None:
        informe.append((correcto, titulo, detalle))

    with conectar(cfg) as conexion:  # rechaza cuentas administradoras
        anotar(True, f"La cuenta {cfg.usuario} no tiene privilegios elevados")
        visibles = {fila[0] for fila in conexion.cursor().execute(_OBJETOS_VISIBLES).fetchall()}
        esperados = {op.definicion.objeto for op in catalogo.operaciones.values()}
        anotar(not visibles - esperados, "El usuario no tiene permisos sobre otros objetos",
               ", ".join(sorted(visibles - esperados)))
        anotar(not esperados - visibles, "El usuario tiene permiso sobre todas las operaciones",
               "sin GRANT o inexistentes: " + ", ".join(sorted(esperados - visibles))
               if esperados - visibles else "")

        for tabla in seguridad.tablas_protegidas:  # nombre validado en ajustes.py
            permitido, motivo = _se_permite(conexion, f"SELECT TOP 1 * FROM {tabla}")
            anotar(not permitido and "permission was denied" in motivo,
                   f"Lectura denegada de {tabla}", motivo)
        miembro = cfg.usuario.replace("]", "]]")
        pruebas = (*PRUEBAS_DENEGADAS,
                   ("Agregarse a un rol", f"ALTER ROLE db_owner ADD MEMBER [{miembro}]"))
        for titulo, sentencia in pruebas:
            permitido, motivo = _se_permite(conexion, sentencia)
            # Un error de sintaxis no demostraría que el permiso está denegado.
            anotar(not permitido and "Incorrect syntax" not in motivo, f"Denegado: {titulo}", motivo)

        # La base debe validar los rangos aunque el backend fallara.
        for op in catalogo.operaciones.values():
            limite = op.definicion.parametros.get("limite")
            if not limite or not op.definicion.ejemplo:
                continue
            try:
                llamada = catalogo.validar(op.nombre, op.definicion.ejemplo)
            except SolicitudRechazada:
                continue  # se informa abajo
            argumentos = tuple(limite.maximo + 1000 if n == "limite" else v for n, v in llamada.valores)
            permitido, motivo = _se_permite(conexion, op.sentencia, argumentos)
            anotar(not permitido, f"{op.nombre}: la base rechaza un límite excesivo", motivo)

    ejecutor = EjecutorSQL(cfg, catalogo)
    for op in catalogo.operaciones.values():
        try:
            resultado = ejecutor.ejecutar(catalogo.validar(op.nombre, op.definicion.ejemplo))
            devueltas = set(resultado.filas[0]) if resultado.filas else set()
            faltan = op.columnas - devueltas - {"total_coincidencias"} if devueltas else set()
            anotar(bool(resultado.filas) and not faltan, f"{op.nombre}: ejecuta el ejemplo",
                   f"{len(resultado.filas)} filas" + (f"; faltan columnas {sorted(faltan)}" if faltan else ""))
        except (SolicitudRechazada, ErrorDeDatos) as exc:
            anotar(False, f"{op.nombre}: ejecuta el ejemplo", str(exc))
    return informe
