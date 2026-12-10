"""Convierte los documentos de la carpeta ``documentos`` a Markdown, sin imágenes.

Formatos: PDF, DOCX, MD y TXT. Para cada uno:

* se conserva la estructura de títulos, que usa el fragmentador;
* cada fila de tabla queda como línea ``columna: valor``, para que ningún
  fragmento pierda la cabecera;
* en PDF se retiran los encabezados y pies repetidos y las líneas de índice;
* las imágenes y los objetos incrustados no se leen.

Un PDF escaneado no tiene texto: requiere reconocimiento óptico (OCR) previo.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import docx
import pymupdf
from docx.table import Table
from docx.text.paragraph import Paragraph

EXTENSIONES = (".pdf", ".docx", ".md", ".txt")
_ESPACIO_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_ESPACIO_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
# Sin conservar ligaduras: así las palabras con "fi" quedan buscables.
_BANDERAS = pymupdf.TEXT_MEDIABOX_CLIP | pymupdf.TEXT_PRESERVE_WHITESPACE
_VINETAS = ("\u2022", "\u25cf", "\u25aa", "\u25e6", "\uf0b7")


def _limpiar(texto: str) -> str:
    texto = texto.replace("\u00a0", " ")
    for vineta in _VINETAS:
        texto = texto.replace(vineta, "- ")
    return re.sub(r"[ \t]+", " ", texto).strip()


def tabla_a_lineas(filas: list[list[str | None]], rotulo: str = "") -> list[str]:
    """La primera fila es la cabecera. ``None`` indica una celda combinada."""
    prefijo = f"{rotulo} | " if rotulo else ""
    if len(filas) < 2:
        return [prefijo + " | ".join(c for c in fila if c) for fila in filas]
    cabecera = [c or "" for c in filas[0]]
    anterior = [""] * len(cabecera)
    lineas = []
    for fila in filas[1:]:
        completa = [anterior[i] if c is None else c for i, c in enumerate(fila)]
        anterior = completa
        pares = [f"{n}: {v}" if n else v for n, v in zip(cabecera, completa) if v]
        if pares:
            lineas.append(f"- {prefijo}" + "; ".join(pares))
    return lineas


# ---------------------------------------------------------------- PDF
def _lineas_de_pagina(pagina, zonas) -> list[dict]:
    salida = []
    for bloque in pagina.get_text("dict", flags=_BANDERAS)["blocks"]:
        if bloque["type"] != 0:  # imagen
            continue
        for linea in bloque["lines"]:
            x0, y0, x1, y1 = linea["bbox"]
            if any(z.contains(pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)) for z in zonas):
                continue
            texto = _limpiar("".join(s["text"] for s in linea["spans"]))
            if texto:
                alto = pagina.rect.height
                salida.append({
                    "y": y0, "texto": texto, "tamano": round(linea["spans"][0]["size"], 1),
                    "margen": y1 < alto * 0.1 or y0 > alto * 0.9,
                })
    return salida


def _firma(texto: str) -> str:
    return re.sub(r"\d+", "#", texto.lower())


def extraer_pdf(ruta: Path, omitir_paginas: tuple[int, ...] = ()) -> str:
    paginas = []
    with pymupdf.open(ruta) as pdf:
        for numero, pagina in enumerate(pdf, start=1):
            if numero in omitir_paginas:
                continue
            tablas = pagina.find_tables().tables
            zonas = [pymupdf.Rect(t.bbox) for t in tablas]
            elementos = _lineas_de_pagina(pagina, zonas)
            for tabla, zona in zip(tablas, zonas):
                filas = [
                    [None if celda is None else _limpiar(pagina.get_text(
                        "text", clip=pymupdf.Rect(celda), flags=_BANDERAS).replace("\n", " "))
                     for celda in fila.cells]
                    for fila in tabla.rows
                ]
                elementos.append({"y": zona.y0, "tabla": tabla_a_lineas(filas)})
            paginas.append(sorted(elementos, key=lambda e: round(e["y"])))

    # Encabezados y pies: líneas del margen que se repiten en muchas páginas.
    repetidas = Counter(
        f for p in paginas for f in {_firma(e["texto"]) for e in p if e.get("margen")}
    )
    umbral = max(3, len(paginas) // 2)
    descartar = {f for f, n in repetidas.items() if n >= umbral}

    # El tamaño de letra más frecuente es el cuerpo; los mayores son títulos.
    tamanos = Counter()
    for pagina in paginas:
        for e in pagina:
            if "texto" in e:
                tamanos[e["tamano"]] += len(e["texto"])
    cuerpo = tamanos.most_common(1)[0][0] if tamanos else 0
    mayores = sorted((t for t in tamanos if t >= cuerpo + 1.5), reverse=True)[:5]

    lineas = [f"# {ruta.stem}", ""]
    for pagina in paginas:
        for e in pagina:
            if "tabla" in e:
                lineas.extend(["", *e["tabla"], ""])
                continue
            texto = e["texto"]
            if (e["margen"] and _firma(texto) in descartar) or re.search(r"\.{5,}\s*\d+$", texto):
                continue
            if e["tamano"] in mayores:
                lineas.extend(["", f"{'#' * (mayores.index(e['tamano']) + 2)} {texto}", ""])
            else:
                lineas.append(texto.lstrip("#"))
    if len("".join(lineas)) < 100:
        raise ValueError(f"{ruta.name} no contiene texto extraíble (¿es un PDF escaneado?).")
    return "\n".join(lineas)


# ---------------------------------------------------------------- DOCX
def _texto_parrafo(elemento) -> str:
    """Incluye el texto de las fórmulas, que ``Paragraph.text`` omite."""
    partes = []
    for nodo in elemento.iter():
        if nodo.tag in (f"{_ESPACIO_W}t", f"{_ESPACIO_M}t"):
            partes.append(nodo.text or "")
        elif nodo.tag in (f"{_ESPACIO_W}tab", f"{_ESPACIO_W}br"):
            if nodo.getparent().tag != f"{_ESPACIO_W}tabs":
                partes.append(" ")
    return _limpiar("".join(partes))


def extraer_docx(ruta: Path) -> str:
    documento = docx.Document(str(ruta))
    lineas = [f"# {ruta.stem}", ""]
    rotulo = ""
    for hijo in documento.element.body.iterchildren():
        etiqueta = hijo.tag.rsplit("}", 1)[-1]
        if etiqueta == "p":
            estilo = Paragraph(hijo, documento).style.name
            texto = _texto_parrafo(hijo)
            if not texto or estilo.lower().startswith(("toc", "tdc")):
                continue
            titulo = re.fullmatch(r"(?:Heading|T[ií]tulo) (\d)", estilo)
            if titulo:
                nivel = min(int(titulo.group(1)) + 1, 6)
                lineas.extend(["", f"{'#' * nivel} {texto}", ""])
                rotulo = ""
            elif estilo.lower().startswith("list") or estilo.lower().startswith("lista"):
                lineas.append(f"- {texto}")
            else:
                lineas.extend([texto.lstrip("#"), ""])
                rotulo = texto if re.match(r"(?i)(tabla|table|cuadro)\s", texto) else ""
        elif etiqueta == "tbl":
            filas = []
            for fila in Table(hijo, documento).rows:
                vistas, celdas = set(), []
                for celda in fila.cells:
                    celdas.append("" if celda._tc in vistas else " / ".join(
                        filter(None, (_texto_parrafo(p._p) for p in celda.paragraphs))))
                    vistas.add(celda._tc)
                filas.append(celdas)
            lineas.extend(["", *tabla_a_lineas(filas, rotulo.split(":")[0]), ""])
    return "\n".join(lineas)


# ---------------------------------------------------------------- Carpeta
def extraer_texto_plano(ruta: Path) -> str:
    texto = ruta.read_text(encoding="utf-8-sig")
    texto = re.sub(r"!\[[^\]]*\]\([^)]*\)|<img\b[^>]*>", "", texto)
    if ruta.suffix.lower() == ".txt":
        return f"# {ruta.stem}\n\n{texto}"
    return texto


def extraer_carpeta(
    origen: Path, destino: Path, omitir_paginas: dict[str, list[int]] | None = None
) -> list[tuple[str, str, int]]:
    """Convierte todos los documentos. Devuelve (original, generado, caracteres)."""
    rutas = sorted(p for p in origen.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONES)
    if not rutas:
        raise ValueError(f"No hay documentos {EXTENSIONES} en {origen}")
    destino.mkdir(parents=True, exist_ok=True)
    for anterior in destino.glob("*.md"):
        anterior.unlink()  # carpeta generada: refleja solo los documentos actuales

    informe, usados = [], set()
    for ruta in rutas:
        extension = ruta.suffix.lower()
        if extension == ".pdf":
            texto = extraer_pdf(ruta, tuple((omitir_paginas or {}).get(ruta.name, ())))
        elif extension == ".docx":
            texto = extraer_docx(ruta)
        else:
            texto = extraer_texto_plano(ruta)
        nombre = f"{ruta.stem}.md" if f"{ruta.stem}.md" not in usados else f"{ruta.stem}_{extension[1:]}.md"
        usados.add(nombre)
        texto = re.sub(r"\n{3,}", "\n\n", texto).strip() + "\n"
        (destino / nombre).write_text(texto, encoding="utf-8")
        informe.append((ruta.name, nombre, len(texto)))
    return informe
