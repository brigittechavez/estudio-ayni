"""Catálogo cerrado de operaciones, construido desde config/negocio.yaml.

La sentencia de cada operación se arma UNA vez, al arrancar, únicamente con
identificadores revisados por el desarrollador y validados con expresiones
regulares (ver ajustes.py). Durante las consultas solo cambian los valores, que
viajan como parámetros ``?``. Ningún texto del usuario ni del modelo forma parte
de una sentencia.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from ajustes import DefOperacion, Negocio, Parametro

FILAS_MAXIMAS_VISTA = 50


class SolicitudRechazada(Exception):
    """La solicitud no puede resolverse. ``tipo``: "aclaracion" o "rechazo"."""

    def __init__(self, tipo: str, mensaje: str):
        super().__init__(mensaje)
        self.tipo = tipo
        self.mensaje = mensaje


@dataclass(frozen=True)
class Operacion:
    definicion: DefOperacion
    sentencia: str

    @property
    def nombre(self) -> str:
        return self.definicion.nombre

    @property
    def columnas(self) -> frozenset[str]:
        return frozenset(self.definicion.columnas)

    @property
    def maximo_filas(self) -> int:
        limite = self.definicion.parametros.get("limite")
        return limite.maximo if limite else FILAS_MAXIMAS_VISTA


@dataclass(frozen=True)
class Llamada:
    """Operación validada. Solo ``Catalogo.validar`` debe construirla."""

    operacion: Operacion
    valores: tuple[tuple[str, object], ...]  # en el orden de la sentencia

    @property
    def argumentos(self) -> tuple:
        return tuple(v for _, v in self.valores)

    @property
    def filtros(self) -> dict:
        return {k: v.isoformat() if isinstance(v, date) else v for k, v in self.valores if v is not None}


def _construir_sentencia(d: DefOperacion) -> str:
    if d.tipo == "vista":
        columnas = ", ".join(d.columnas)
        return f"SELECT TOP ({FILAS_MAXIMAS_VISTA}) {columnas} FROM {d.objeto} ORDER BY {d.columnas[0]}"
    marcadores = ", ".join(f"@{nombre} = ?" for nombre in d.parametros)
    return f"EXEC {d.objeto} {marcadores}".strip()


class Catalogo:
    def __init__(self, negocio: Negocio):
        self.negocio = negocio
        self.operaciones = {
            d.nombre: Operacion(d, _construir_sentencia(d)) for d in negocio.operaciones
        }

    @property
    def tipos_de_parametros(self) -> dict[str, str]:
        return {n: p.tipo for d in self.negocio.operaciones for n, p in d.parametros.items()}

    def _convertir(self, nombre: str, p: Parametro, valor):
        """Devuelve el valor tipado o lanza ``ValueError`` con el motivo."""
        if p.tipo == "booleano":
            if not isinstance(valor, bool):
                raise ValueError(f"{nombre}: debe ser verdadero o falso")
            return valor
        if p.tipo == "entero":
            if type(valor) is not int:
                raise ValueError(f"{nombre}: debe ser un número entero")
            if not p.minimo <= valor <= p.maximo:
                raise ValueError(f"{nombre}: debe estar entre {p.minimo} y {p.maximo}")
            return valor
        if not isinstance(valor, str):
            raise ValueError(f"{nombre}: debe ser texto")
        if p.tipo == "codigo":
            definicion = self.negocio.codigos[p.codigo]
            if not re.fullmatch(definicion.patron, valor):
                raise ValueError(f"{nombre}: formato no válido (ejemplo: {definicion.ejemplo})")
            return valor
        if p.tipo == "opcion":
            opciones = self.negocio.opciones(p)
            if valor not in opciones:
                raise ValueError(f"{nombre}: use uno de estos valores: {', '.join(opciones)}")
            return valor
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
            raise ValueError(f"{nombre}: la fecha debe tener el formato AAAA-MM-DD")
        try:
            fecha = date.fromisoformat(valor)
        except ValueError:
            raise ValueError(f"{nombre}: la fecha no existe") from None
        if not date(2000, 1, 1) <= fecha <= date(2100, 12, 31):
            raise ValueError(f"{nombre}: fecha fuera del intervalo admitido")
        return fecha

    def validar(self, nombre: str, parametros: dict) -> Llamada:
        """Convierte una intención (nombre y parámetros) en una llamada autorizada."""
        operacion = self.operaciones.get(nombre) if isinstance(nombre, str) else None
        if operacion is None:
            raise SolicitudRechazada("rechazo", "La operación solicitada no está autorizada.")
        if not isinstance(parametros, dict):
            raise SolicitudRechazada("rechazo", "Parámetros con formato no válido.")

        d = operacion.definicion
        presentes = {k: v for k, v in parametros.items() if v is not None}

        def precisar(motivo: str):
            raise SolicitudRechazada("aclaracion", f"Precise la consulta '{nombre}': {motivo}.")

        desconocidos = set(presentes) - set(d.parametros)
        if desconocidos:
            precisar(f"no admite el filtro {', '.join(sorted(map(str, desconocidos)))}")
        valores: dict[str, object] = {}
        for clave, p in d.parametros.items():
            if clave not in presentes:
                if p.obligatorio:
                    precisar(f"falta el dato obligatorio {clave}")
                valores[clave] = p.defecto
                continue
            try:
                valores[clave] = self._convertir(clave, p, presentes[clave])
            except ValueError as exc:
                precisar(str(exc))

        if d.rango_fechas:
            desde, hasta = valores[d.rango_fechas.desde], valores[d.rango_fechas.hasta]
            if (desde is None) != (hasta is None):
                precisar("indique las fechas inicial y final")
            if desde is not None:
                if desde > hasta:
                    precisar("la fecha inicial es posterior a la final")
                if (hasta - desde).days > d.rango_fechas.max_dias:
                    precisar(f"el periodo no puede superar {d.rango_fechas.max_dias} días")
        if d.requiere_alguno and not any(
            all(valores[n] not in (None, False) for n in grupo) for grupo in d.requiere_alguno
        ):
            alternativas = " o ".join(" y ".join(grupo) for grupo in d.requiere_alguno)
            precisar(f"indique al menos {alternativas}")
        return Llamada(operacion, tuple(valores.items()))
