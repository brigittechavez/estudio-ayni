"""Procesamiento de texto: normalización, tokenización y fragmentación de documentos.

La fragmentación divide cada documento por sus títulos en unidades de tamaño
controlado que conservan su origen.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from documentos import Documento

# Palabras funcionales de uso frecuente en español. Se excluye deliberadamente
# la negación ("no", "sin"), porque cambia el sentido de una frase.
STOPWORDS_ES = frozenset(
    """
    a al algo ante aqui asi aun cada como con contra cual cuales cuando de del desde donde
    durante e el ella ellas ello ellos en entre era eran es esa esas ese eso esos esta estas
    este esto estos fue fueron ha han hasta hay la las le les lo los mas me mi mis mucho muy
    ni nos nosotros o os otra otras otro otros para pero por porque que quien quienes se
    segun ser si sobre su sus tambien tanto te tiene tienen todo todos tu tus un una unas
    uno unos y ya
    """.split()
)

_PATRON_TOKEN = re.compile(r"\d+(?:[.,]\d+)?|[a-zñ]+")
_PATRON_ENCABEZADO = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


# ---------------------------------------------------------------------------
# Preprocesamiento léxico
# ---------------------------------------------------------------------------

def normalizar(texto: str) -> str:
    """Convierte a minúsculas, elimina tildes y colapsa espacios.

    Se preserva la letra "ñ", que distingue palabras (por ejemplo, "año" y "ano").
    La descomposición Unicode NFD separa cada letra de su signo diacrítico,
    el cual se descarta posteriormente.
    """
    texto = texto.lower().replace("ñ", "\x00")
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = texto.replace("\x00", "ñ")
    return re.sub(r"\s+", " ", texto).strip()


def tokenizar(texto: str) -> list[str]:
    """Divide un texto normalizado en tokens: palabras y cifras (p. ej. 99.5)."""
    return _PATRON_TOKEN.findall(texto)


def quitar_stopwords(tokens: list[str]) -> list[str]:
    """Elimina las palabras funcionales de la lista de tokens."""
    return [t for t in tokens if t not in STOPWORDS_ES]


def preprocesar(texto: str) -> list[str]:
    """Aplica el flujo completo: normalización, tokenización y filtrado de stopwords."""
    return quitar_stopwords(tokenizar(normalizar(texto)))


# ---------------------------------------------------------------------------
# Fragmentación
# ---------------------------------------------------------------------------

@dataclass
class Seccion:
    """Porción de un documento delimitada por encabezados."""

    titulo: str
    texto: str


@dataclass
class Fragmento:
    """Unidad mínima de recuperación, con la trazabilidad de su origen."""

    id: str
    documento: str
    seccion: str
    texto: str
    posicion: int

    @property
    def texto_indexable(self) -> str:
        """Texto que se indexa: la ruta de la sección precede al contenido.

        Incluir la sección aporta contexto (por ejemplo, "Garantías > Plazos")
        que mejora la recuperación de fragmentos que no repiten el tema.
        """
        return f"{self.seccion}\n{self.texto}"


def dividir_en_secciones(documento: Documento) -> list[Seccion]:
    """Divide un documento Markdown por encabezados, conservando la jerarquía.

    El título de cada sección es la ruta completa, por ejemplo
    "Despacho > Plazos de despacho".
    Un documento sin encabezados se trata como una única sección.
    """
    if documento.extension != ".md":
        return [Seccion(titulo=documento.titulo, texto=documento.texto.strip())]

    secciones: list[Seccion] = []
    pila: list[tuple[int, str]] = []
    ruta = documento.titulo
    buffer: list[str] = []
    en_codigo = False

    def cerrar_seccion() -> None:
        contenido = "\n".join(buffer).strip()
        if contenido:
            secciones.append(Seccion(titulo=ruta, texto=contenido))
        buffer.clear()

    for linea in documento.texto.splitlines():
        if linea.strip().startswith("```"):
            en_codigo = not en_codigo
        coincidencia = None if en_codigo else _PATRON_ENCABEZADO.match(linea)
        if coincidencia:
            cerrar_seccion()
            nivel, titulo = len(coincidencia.group(1)), coincidencia.group(2)
            while pila and pila[-1][0] >= nivel:
                pila.pop()
            pila.append((nivel, titulo))
            ruta = " > ".join(t for _, t in pila)
        else:
            buffer.append(linea)
    cerrar_seccion()
    return secciones


def _partir_bloque(bloque: str, tam_max: int) -> list[str]:
    """Divide un bloque extenso por líneas y, si es necesario, por palabras."""
    if len(bloque) <= tam_max:
        return [bloque]
    piezas: list[str] = []
    actual = ""
    for linea in bloque.splitlines():
        while len(linea) > tam_max:  # línea individual demasiado larga
            corte = linea.rfind(" ", 0, tam_max)
            corte = corte if corte > 0 else tam_max
            if actual:
                piezas.append(actual)
                actual = ""
            piezas.append(linea[:corte].strip())
            linea = linea[corte:].strip()
        candidato = f"{actual}\n{linea}" if actual else linea
        if len(candidato) <= tam_max:
            actual = candidato
        else:
            piezas.append(actual)
            actual = linea
    if actual:
        piezas.append(actual)
    return piezas


def _cola(texto: str, n: int) -> str:
    """Devuelve los últimos ``n`` caracteres sin iniciar a mitad de una palabra."""
    if len(texto) <= n:
        return texto
    cola = texto[-n:]
    if not texto[-n - 1].isspace():
        _, _, resto = cola.partition(" ")
        cola = resto or cola
    return cola.strip()


def _dividir_texto(texto: str, tam_max: int, solapamiento: int) -> list[str]:
    """Agrupa párrafos hasta ``tam_max`` caracteres y aplica solapamiento."""
    bloques = [b.strip() for b in re.split(r"\n\s*\n", texto) if b.strip()]
    piezas = [p for b in bloques for p in _partir_bloque(b, tam_max)]

    fragmentos: list[str] = []
    actual = ""
    for pieza in piezas:
        candidato = f"{actual}\n\n{pieza}" if actual else pieza
        if len(candidato) <= tam_max:
            actual = candidato
        else:
            fragmentos.append(actual)
            actual = pieza
    if actual:
        fragmentos.append(actual)

    if solapamiento > 0 and len(fragmentos) > 1:
        con_solape = [fragmentos[0]]
        for previo, siguiente in zip(fragmentos, fragmentos[1:]):
            con_solape.append(f"{_cola(previo, solapamiento)}\n{siguiente}")
        return con_solape
    return fragmentos


def fragmentar_documento(
    documento: Documento, tam_max: int = 800, solapamiento: int = 100
) -> list[Fragmento]:
    """Divide un documento en fragmentos de hasta ``tam_max`` caracteres.

    Parámetros:
        tam_max: longitud máxima aproximada de cada fragmento, en caracteres.
        solapamiento: caracteres del fragmento anterior que se repiten al inicio
            del siguiente dentro de una misma sección. Evita perder el contexto
            cuando una idea queda en el límite entre dos fragmentos.
    """
    if tam_max <= 0 or not 0 <= solapamiento < tam_max:
        raise ValueError("Se requiere tam_max > 0 y 0 <= solapamiento < tam_max.")

    fragmentos: list[Fragmento] = []
    for seccion in dividir_en_secciones(documento):
        for texto in _dividir_texto(seccion.texto, tam_max, solapamiento):
            posicion = len(fragmentos)
            fragmentos.append(
                Fragmento(
                    id=f"{documento.nombre}#{posicion:02d}",
                    documento=documento.nombre,
                    seccion=seccion.titulo,
                    texto=texto,
                    posicion=posicion,
                )
            )
    return fragmentos


def fragmentar_corpus(
    documentos: list[Documento], tam_max: int = 800, solapamiento: int = 100
) -> list[Fragmento]:
    """Fragmenta todos los documentos y concatena los resultados."""
    return [
        f
        for d in documentos
        for f in fragmentar_documento(d, tam_max=tam_max, solapamiento=solapamiento)
    ]
