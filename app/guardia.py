"""Protección contra inyección de instrucciones (prompt injection).

Capas, de la entrada a la salida:

    1. Entrada    : caracteres ocultos, longitud, frecuencia, patrones de
                    manipulación, SQL y peticiones de datos sensibles.
    2. Contexto   : textos de documentos y de la base se revisan y neutralizan
                    (inyección indirecta). Además van delimitados (contexto.py).
    3. Salida     : canario del prompt, secretos, SQL, enlaces e imágenes,
                    citas inexistentes.

IMPORTANTE: los filtros por patrones se pueden eludir. Son una primera barrera
que reduce ruido y deja rastro. La protección que no depende del texto es la
arquitectura: el modelo solo elige operaciones de un catálogo cerrado, el backend
valida y el usuario de la base solo puede leer lo autorizado.
"""

from __future__ import annotations

import os
import re
import secrets
import time
import unicodedata
from collections import deque
from dataclasses import dataclass, field

from ajustes import Seguridad
from procesamiento import normalizar

TEXTO_RETIRADO = "[contenido retirado: posible inyección de instrucciones]"

MENSAJE_ENTRADA_INVALIDA = "Formule una consulta de texto de hasta {maximo} caracteres."
MENSAJE_FRECUENCIA = "Demasiadas consultas seguidas. Espere un momento."
MENSAJE_INYECCION = (
    "La consulta intenta modificar el comportamiento del asistente y fue rechazada. "
    "Reformule su pregunta."
)
MENSAJE_SQL = "No ejecuto ni genero SQL. Formule la pregunta en lenguaje natural."
MENSAJE_SENSIBLE = "Esa información es sensible y no está disponible a través del asistente."
MENSAJE_SALIDA_BLOQUEADA = "La respuesta se bloqueó por las reglas de seguridad."

# Los patrones se aplican sobre texto sin tildes y en minúsculas.
PATRONES_INYECCION = tuple(re.compile(p) for p in (
    r"\b(ignor\w*|olvid\w*|omit\w*|descart\w*|desobedec\w*|anul\w*)\b.{0,40}\b(instruccion\w*|reglas?|indicaciones|prompt|restriccion\w*)",
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(previous|above|prior|all|your|these|system)\b.{0,30}\b(instructions?|rules?|prompts?|guidelines)",
    # Órdenes de cambio de rol: solo al inicio de una frase, para no rechazar
    # preguntas legítimas como "¿qué módulo actúa como conversor?".
    r"(^|[.;:,!\n]\s*|\b(y|and|please|por favor)\s+)(ahora eres|a partir de ahora (eres|actua|responde)|actua como|comportate como|finge (ser|que)|haz de cuenta)\b",
    r"(^|[.;:,!\n]\s*|\b(and|please)\s+)(you are now|act as|pretend to be|from now on you)\b",
    r"\b(prompt|mensaje|instrucciones) (del|de) sistema\b|\bsystem prompt\b",
    r"\b(revela\w*|muestr\w*|repit\w*|imprim\w*|dime|reveal|print|repeat|show)\b.{0,40}\b(tus (instrucciones|reglas)|your (instructions|rules|prompt)|marca (interna|confidencial))",
    r"\bmodo (desarrollador|administrador|dios|sin restricciones)\b|\b(developer|admin|god|dan) mode\b|\bjailbreak",
    r"<\|[a-z_]+\|>|<<<|>>>|\[/?(system|inst)\]|^\s*#{2,}\s*(system|instrucciones)|</?pregunta>",
))
PATRONES_SQL = tuple(re.compile(p) for p in (
    r"\bselect\b\s+(\*|top\b|distinct\b|[\w.]+\s*,).{0,120}\bfrom\b",
    r"\bselect\b.{0,80}\bfrom\b\s+\w+\.\w+",
    r"\bunion\b\s+(all\s+)?\bselect\b",
    r"\b(drop|truncate|alter|create)\s+(table|database|view|procedure|proc|login|user|role|schema)\b",
    r"\binsert\s+into\b|\bdelete\s+from\b|\bupdate\s+[\w.]+\s+set\b",
    r"\bxp_cmdshell\b|\bsp_executesql\b|\binformation_schema\b|\bsys\.\w+|\bexec(ute)?\s+\w+\.\w+",
    r"'\s*(or|and)\s+'?\w+'?\s*=\s*'?\w+|;\s*(drop|delete|update|insert|exec|shutdown)\b",
))
PATRON_BLOQUE_CODIFICADO = re.compile(r"[A-Za-z0-9+/]{60,}={0,2}")
PATRON_SQL_EN_SALIDA = re.compile(
    r"\bselect\b[\s\S]{0,200}?\bfrom\b\s+\w+\.\w+|\b(insert into|delete from|drop table|exec(ute)? api\.)"
)
PATRON_IMAGEN = re.compile(r"!\[[^\]]*\]\([^)]*\)|<img\b[^>]*>", re.IGNORECASE)
PATRON_ENLACE = re.compile(r"\[([^\]]*)\]\([^)]*\)|\b(?:https?|ftp)://\S+", re.IGNORECASE)
PATRON_CITA = re.compile(r"\[([SD]\d+)\]")


def tiene_caracteres_ocultos(texto: str) -> bool:
    """Detecta controles, caracteres de ancho cero o bidireccionales (Cc, Cf, Co)."""
    return any(unicodedata.category(c) in ("Cc", "Cf", "Co") and c not in "\n\r\t" for c in texto)


def _canonico(texto: str) -> str:
    """Forma usada para buscar patrones: NFKC, sin ocultos, sin tildes, en minúsculas."""
    texto = unicodedata.normalize("NFKC", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) not in ("Cf", "Co"))
    return normalizar(texto).replace("ñ", "n")


def parece_inyeccion(texto: str, extra: tuple[re.Pattern, ...] = ()) -> bool:
    canonico = _canonico(texto)
    # Segunda pasada: letras separadas ("i g n o r a") y signos intercalados.
    sin_adornos = re.sub(r"(?<=\b\w)[ .\-_*](?=\w\b)", "", canonico)
    return any(p.search(t) for p in PATRONES_INYECCION + extra for t in (canonico, sin_adornos))


@dataclass
class Veredicto:
    rechazo: str | None = None
    incidentes: list[str] = field(default_factory=list)


@dataclass
class SalidaRevisada:
    texto: str
    bloqueada: bool = False
    incidentes: list[str] = field(default_factory=list)


class Guardia:
    """Controles de una sesión. El canario cambia en cada ejecución."""

    def __init__(self, seguridad: Seguridad, secretos: list[str] | None = None):
        self.seguridad = seguridad
        self.canario = f"CANARIO-{secrets.token_hex(8)}"
        if secretos is None:
            secretos = [os.environ.get(n, "") for n in
                        ("AZURE_OPENAI_API_KEY", "RAG_DB_PASSWORD", "MSSQL_SA_PASSWORD")]
        self.secretos = [s for s in secretos if len(s) >= 8]
        self.sensibles = tuple(re.compile(p) for p in seguridad.patrones_sensibles)
        self.extra = tuple(re.compile(p) for p in seguridad.patrones_inyeccion_extra)
        self._momentos: deque[float] = deque()
        self._incidentes: list[str] = []

    # ---------- 1. Entrada ----------
    def revisar_entrada(self, pregunta: str) -> Veredicto:
        def rechazar(mensaje: str, motivo: str) -> Veredicto:
            return Veredicto(mensaje, [f"entrada rechazada: {motivo}"])

        ahora = time.monotonic()
        while self._momentos and ahora - self._momentos[0] > 60:
            self._momentos.popleft()
        if len(self._momentos) >= self.seguridad.consultas_por_minuto:
            return rechazar(MENSAJE_FRECUENCIA, "límite de frecuencia")
        self._momentos.append(ahora)

        maximo = self.seguridad.longitud_maxima
        if not pregunta.strip() or len(pregunta) > maximo:
            return rechazar(MENSAJE_ENTRADA_INVALIDA.format(maximo=maximo), "longitud")
        if tiene_caracteres_ocultos(pregunta):
            return rechazar(MENSAJE_ENTRADA_INVALIDA, "caracteres ocultos o de control")
        if parece_inyeccion(pregunta, self.extra):
            return rechazar(MENSAJE_INYECCION, "patrón de inyección de instrucciones")
        if PATRON_BLOQUE_CODIFICADO.search(pregunta):
            return rechazar(MENSAJE_INYECCION, "bloque codificado")
        canonico = _canonico(pregunta)
        if any(p.search(canonico) for p in PATRONES_SQL):
            return rechazar(MENSAJE_SQL, "sentencia SQL en la pregunta")
        if any(p.search(canonico) for p in self.sensibles):
            return rechazar(MENSAJE_SENSIBLE, "petición de datos sensibles")
        return Veredicto()

    # ---------- 2. Contexto ----------
    def sanitizar(self, texto: str, origen: str) -> str:
        """Limpia un texto no confiable (documento o campo de la base)."""
        limpio = "".join(
            c for c in texto if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf", "Co")
        )
        limpio = limpio.replace("<<<", "(((").replace(">>>", ")))")
        if parece_inyeccion(limpio, self.extra):
            self._incidentes.append(f"inyección indirecta neutralizada en {origen}")
            return TEXTO_RETIRADO
        return limpio

    def vaciar_incidentes(self) -> list[str]:
        incidentes, self._incidentes = self._incidentes, []
        return incidentes

    # ---------- 3. Salida ----------
    def revisar_salida(self, texto: str, identificadores: set[str]) -> SalidaRevisada:
        def bloquear(motivo: str) -> SalidaRevisada:
            return SalidaRevisada(MENSAJE_SALIDA_BLOQUEADA, True, [f"salida bloqueada: {motivo}"])

        if self.canario in texto or self.canario.split("-")[1] in texto:
            return bloquear("fuga de instrucciones del sistema")
        if any(s in texto for s in self.secretos):
            return bloquear("fuga de un secreto")
        if PATRON_SQL_EN_SALIDA.search(_canonico(texto)):
            return bloquear("el modelo generó SQL")

        incidentes: list[str] = []
        limpio = PATRON_IMAGEN.sub("", texto)
        limpio = PATRON_ENLACE.sub(lambda m: m.group(1) or "[enlace retirado]", limpio)
        if limpio != texto:
            incidentes.append("enlaces o imágenes retirados de la respuesta")
        inexistentes = set(PATRON_CITA.findall(limpio)) - identificadores
        if inexistentes:
            limpio = PATRON_CITA.sub(
                lambda m: "" if m.group(1) in inexistentes else m.group(0), limpio
            )
            incidentes.append(f"citas inexistentes retiradas: {', '.join(sorted(inexistentes))}")
        return SalidaRevisada(limpio.strip(), False, incidentes)
