"""Rutas del proyecto y lectura validada de la configuración del negocio.

Un error de escritura en los archivos YAML se detecta aquí con un mensaje claro,
antes de conectarse a cualquier servicio.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from string import Formatter
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from configuracion import ConfiguracionError

RAIZ = Path(__file__).resolve().parents[1]
CARPETA_CONFIG = RAIZ / "config"
CARPETA_DOCUMENTOS = RAIZ / "documentos"
CARPETA_SQL = RAIZ / "base_datos"
CARPETA_DATOS = RAIZ / "datos"  # generada; puede borrarse
CARPETA_MARKDOWN = CARPETA_DATOS / "markdown"
CARPETA_EMBEDDINGS = CARPETA_DATOS / "embeddings"
ARCHIVO_CACHE = CARPETA_DATOS / "consultas.sqlite"
ARCHIVO_REGISTRO = CARPETA_DATOS / "registro.jsonl"

Identificador = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Empresa(_Estricto):
    nombre: str
    rubro: str


class Documental(_Estricto):
    descripcion: str
    tamano_fragmento: int = Field(1000, ge=200, le=4000)
    solapamiento: int = Field(0, ge=0, le=500)
    fragmentos_contexto: int = Field(6, ge=1, le=20)
    umbral_similitud: float = Field(0.25, ge=0, le=1)
    omitir_paginas: dict[str, list[int]] = {}


class Codigo(_Estricto):
    patron: str
    ejemplo: str

    @model_validator(mode="after")
    def _coherente(self):
        if not re.fullmatch(self.patron, self.ejemplo):
            raise ValueError(f"el ejemplo '{self.ejemplo}' no cumple el patrón '{self.patron}'")
        return self


class Parametro(_Estricto):
    tipo: Literal["codigo", "opcion", "entero", "fecha", "booleano"]
    codigo: str | None = None
    valores: str | list[str] | None = None
    minimo: int | None = None
    maximo: int | None = Field(None, le=200)
    defecto: bool | int | str | None = None
    obligatorio: bool = False
    en_pregunta: bool = False


class RangoFechas(_Estricto):
    desde: str
    hasta: str
    max_dias: int = Field(366, ge=1, le=3660)


class Enlace(_Estricto):
    columnas: list[Identificador] = Field(min_length=1)
    consulta: str


class DefOperacion(_Estricto):
    nombre: Identificador
    descripcion: str
    tipo: Literal["procedimiento", "vista"]
    objeto: str
    parametros: dict[Identificador, Parametro] = {}
    requiere_alguno: list[list[str]] = []
    rango_fechas: RangoFechas | None = None
    columnas: list[Identificador] = Field(min_length=1)
    enlaces: Enlace | None = None
    ejemplo: dict = {}

    @model_validator(mode="after")
    def _coherente(self):
        # Solo estos nombres pueden formar parte de la sentencia que se ejecuta.
        patron = r"api\.usp_[a-z0-9_]+" if self.tipo == "procedimiento" else r"info\.vw_[a-z0-9_]+"
        if not re.fullmatch(patron, self.objeto):
            raise ValueError(f"{self.nombre}: 'objeto' debe cumplir {patron}")
        if self.tipo == "vista" and self.parametros:
            raise ValueError(f"{self.nombre}: las vistas no admiten parámetros; use un procedimiento")
        referencias = [n for grupo in self.requiere_alguno for n in grupo] + list(self.ejemplo)
        if self.rango_fechas:
            referencias += [self.rango_fechas.desde, self.rango_fechas.hasta]
        desconocidos = set(referencias) - set(self.parametros)
        if desconocidos:
            raise ValueError(f"{self.nombre}: parámetros no declarados: {sorted(desconocidos)}")
        if self.enlaces:
            usados = {campo for _, campo, _, _ in Formatter().parse(self.enlaces.consulta) if campo}
            if not usados <= set(self.enlaces.columnas) <= set(self.columnas):
                raise ValueError(f"{self.nombre}: 'enlaces' usa columnas no declaradas")
        return self


class Negocio(_Estricto):
    empresa: Empresa
    fecha_referencia: date | None = None
    documental: Documental
    valores: dict[str, list[str]] = {}
    codigos: dict[str, Codigo] = {}
    sustantivos_cantidad: list[str] = ["registros", "resultados", "filas"]
    ejemplo_router: str = ""
    operaciones: list[DefOperacion] = Field(min_length=1)

    @model_validator(mode="after")
    def _coherente(self):
        nombres = [o.nombre for o in self.operaciones]
        if len(nombres) != len(set(nombres)):
            raise ValueError("hay operaciones con el mismo nombre")
        tipos: dict[str, str] = {}
        for operacion in self.operaciones:
            for nombre, p in operacion.parametros.items():
                donde = f"{operacion.nombre}.{nombre}"
                if tipos.setdefault(nombre, p.tipo) != p.tipo:
                    raise ValueError(f"el parámetro '{nombre}' tiene tipos distintos según la operación")
                if p.tipo == "codigo" and p.codigo not in self.codigos:
                    raise ValueError(f"{donde}: el código '{p.codigo}' no está en 'codigos'")
                if p.tipo == "opcion" and not self.opciones(p):
                    raise ValueError(f"{donde}: indique 'valores' (lista o nombre de 'valores')")
                if p.tipo == "entero" and (p.minimo is None or p.maximo is None):
                    raise ValueError(f"{donde}: indique 'minimo' y 'maximo'")
        return self

    def opciones(self, parametro: Parametro) -> list[str]:
        if isinstance(parametro.valores, str):
            return self.valores.get(parametro.valores, [])
        return parametro.valores or []

    @property
    def hoy(self) -> str:
        return (self.fecha_referencia or date.today()).isoformat()


class Vigencias(_Estricto):
    router: int = 86400
    embedding: int = 604800
    sql: int = 60
    respuesta: int = 600


class Seguridad(_Estricto):
    longitud_maxima: int = Field(500, ge=50, le=4000)
    consultas_por_minuto: int = Field(20, ge=1)
    maximo_operaciones: int = Field(3, ge=1, le=5)
    datos_sensibles_descripcion: str
    patrones_sensibles: list[str] = []
    patrones_inyeccion_extra: list[str] = []
    columnas_prohibidas: list[str] = []
    tablas_protegidas: list[Annotated[str, Field(pattern=r"^[a-z]+\.[a-z0-9_]+$")]] = []
    cache: Vigencias = Vigencias()

    @model_validator(mode="after")
    def _patrones_validos(self):
        for patron in self.patrones_sensibles + self.patrones_inyeccion_extra:
            try:
                re.compile(patron)
            except re.error as exc:
                raise ValueError(f"expresión regular no válida '{patron}': {exc}") from exc
        return self


def leer_yaml(ruta: Path):
    if not ruta.is_file():
        raise ConfiguracionError(f"No se encontró {ruta}")
    try:
        return yaml.safe_load(ruta.read_text(encoding="utf-8-sig"))
    except yaml.YAMLError as exc:
        raise ConfiguracionError(f"{ruta.name} tiene un error de formato YAML:\n{exc}") from exc


def _validar(modelo: type[BaseModel], ruta: Path):
    try:
        return modelo.model_validate(leer_yaml(ruta) or {})
    except ValidationError as exc:
        detalle = "\n".join(
            f"  - {'.'.join(map(str, e['loc'])) or '(general)'}: {e['msg']}" for e in exc.errors()
        )
        raise ConfiguracionError(f"Revise {ruta.name}:\n{detalle}") from exc


def cargar_ajustes(carpeta: Path = CARPETA_CONFIG) -> tuple[Negocio, Seguridad]:
    negocio = _validar(Negocio, carpeta / "negocio.yaml")
    seguridad = _validar(Seguridad, carpeta / "seguridad.yaml")
    for operacion in negocio.operaciones:
        for columna in operacion.columnas:
            prohibida = next((p for p in seguridad.columnas_prohibidas if p in columna), None)
            if prohibida:
                raise ConfiguracionError(
                    f"La operación '{operacion.nombre}' expone la columna prohibida '{columna}'."
                )
    return negocio, seguridad


def cargar_reglas(carpeta: Path = CARPETA_CONFIG) -> str:
    ruta = carpeta / "reglas.md"
    texto = ruta.read_text(encoding="utf-8-sig").strip() if ruta.is_file() else ""
    if not texto:
        raise ConfiguracionError("config/reglas.md no existe o está vacío.")
    return texto
