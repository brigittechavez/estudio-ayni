"""Contexto consolidado: une los datos de la base y los fragmentos documentales.

Cada bloque tiene un identificador citable ([S1] datos, [D1] documentos) y se
delimita con una marca aleatoria distinta en cada consulta, que el contenido no
puede adivinar para hacerse pasar por instrucciones.
"""

from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass
from typing import Callable

from catalogo import Catalogo
from ejecutor_sql import ResultadoSQL
from resultados import Resultado

MAXIMO_ENLACES = 4
Sanitizador = Callable[[str, str], str]  # (texto, origen) -> texto seguro

# Solo valores con esta forma pueden alimentar la búsqueda documental.
_VALOR_ENLACE = re.compile(r"^[\w +()./,\-]{1,60}$")


@dataclass
class ContextoConsolidado:
    texto: str
    marca: str
    fuentes: list[str]

    @property
    def identificadores(self) -> set[str]:
        return {f.split("]")[0].lstrip("[") for f in self.fuentes}


def consultas_enlazadas(catalogo: Catalogo, resultados: list[ResultadoSQL]) -> list[str]:
    """Deriva búsquedas documentales a partir de los datos (ver 'enlaces' en negocio.yaml).

    Use solo columnas de valores cerrados (categorías, estados), nunca texto libre.
    """
    consultas: list[str] = []
    for resultado in resultados:
        enlace = catalogo.operaciones[resultado.operacion].definicion.enlaces
        if not enlace:
            continue
        for fila in resultado.filas:
            valores = {c: str(fila.get(c) or "") for c in enlace.columnas}
            if not all(_VALOR_ENLACE.match(v) for v in valores.values()):
                continue
            consulta = enlace.consulta.format_map(valores)
            if consulta not in consultas:
                consultas.append(consulta)
    return consultas[:MAXIMO_ENLACES]


def construir_contexto(
    datos: list[ResultadoSQL], documentos: list[Resultado], sanitizar: Sanitizador
) -> ContextoConsolidado:
    """Arma el contexto. ``sanitizar`` se aplica a todo texto no confiable."""
    marca = secrets.token_hex(8)
    bloques, fuentes = [], []

    def bloque(identificador: str, encabezado: str, cuerpo: str) -> None:
        bloques.append(
            f"<<<INICIO {marca} id={identificador} {encabezado}>>>\n{cuerpo}\n<<<FIN {marca}>>>"
        )

    for n, r in enumerate(datos, start=1):
        ident = f"S{n}"
        filtros = json.dumps(r.filtros, ensure_ascii=False)
        filas = [
            {k: sanitizar(v, f"{ident}.{k}") if isinstance(v, str) else v for k, v in fila.items()}
            for fila in r.filas
        ]
        cuerpo = "\n".join(json.dumps(f, ensure_ascii=False) for f in filas) or "(sin registros)"
        bloque(ident, f"tipo=datos operacion={r.operacion} filtros={filtros} "
                      f"total={r.total} mostrados={len(r.filas)}", cuerpo)
        fuentes.append(f"[{ident}] Base de datos: {r.operacion} {filtros} "
                       f"({len(r.filas)} de {r.total} registros)")

    for n, r in enumerate(documentos, start=1):
        ident = f"D{n}"
        f = r.fragmento
        seccion = f.seccion.split(" > ", 1)[-1]
        bloque(ident, "tipo=documento",
               f"Fuente: {f.documento} | {seccion}\n{sanitizar(f.texto, f.id)}")
        fuentes.append(f"[{ident}] {f.documento} | {seccion} (similitud {r.puntaje:.2f})")

    return ContextoConsolidado("\n\n".join(bloques), marca, fuentes)
