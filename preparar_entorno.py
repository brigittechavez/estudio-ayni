"""Crea o completa el archivo ``.env``.

    py preparar_entorno.py
    py preparar_entorno.py --azure-desde RUTA\\otro.env   (reutiliza las variables AZURE_*)

Genera contraseñas aleatorias, no sobrescribe valores existentes y comprueba que
los nombres de la base y del usuario sean identificadores válidos.
"""

from __future__ import annotations

import argparse
import re
import secrets
import string
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ARCHIVO = RAIZ / ".env"
EJEMPLO = RAIZ / ".env.example"
IDENTIFICADORES = ("RAG_DB_NOMBRE", "RAG_DB_USUARIO")
CONTRASENAS = ("MSSQL_SA_PASSWORD", "RAG_DB_PASSWORD")


def leer(ruta: Path | None) -> dict[str, str]:
    valores: dict[str, str] = {}
    if ruta and ruta.is_file():
        for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
            if "=" in linea and not linea.lstrip().startswith("#"):
                clave, _, valor = linea.partition("=")
                valores[clave.strip()] = valor.strip()
    return valores


def contrasena(longitud: int = 28) -> str:
    """Cumple la política de SQL Server y es segura dentro de un archivo .env."""
    alfabeto = string.ascii_letters + string.digits + "-_."
    while True:
        texto = "".join(secrets.choice(alfabeto) for _ in range(longitud))
        if (texto[0].isalnum() and any(c.islower() for c in texto) and any(c.isupper() for c in texto)
                and any(c.isdigit() for c in texto) and any(c in "-_." for c in texto)):
            return texto


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Prepara el archivo .env")
    parser.add_argument("--azure-desde", type=Path)
    args = parser.parse_args()
    if args.azure_desde and not args.azure_desde.is_file():
        raise SystemExit(f"No existe el archivo: {args.azure_desde}")

    actuales, origen_azure = leer(ARCHIVO), leer(args.azure_desde)
    lineas, informe = [], []
    for linea in EJEMPLO.read_text(encoding="utf-8").splitlines():
        if "=" not in linea or linea.lstrip().startswith("#"):
            lineas.append(linea)
            continue
        clave, _, defecto = linea.partition("=")
        if actuales.get(clave):
            valor, nota = actuales[clave], "conservado"
        elif clave in CONTRASENAS:
            valor, nota = contrasena(), "generado"
        elif clave.startswith("AZURE_") and origen_azure.get(clave):
            valor, nota = origen_azure[clave], "copiado"
        else:
            valor, nota = defecto, "valor inicial" if defecto else "PENDIENTE: complete el valor"
        if clave in IDENTIFICADORES and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,60}", valor):
            raise SystemExit(f"{clave} solo admite letras, números y guion bajo.")
        if clave == "RAG_DB_USUARIO" and valor.lower() == "sa":
            raise SystemExit("El asistente no puede usar la cuenta administradora.")
        lineas.append(f"{clave}={valor}")
        informe.append(f"  {clave:<36} {nota}")

    ARCHIVO.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"Archivo {ARCHIVO.name} listo:")
    print("\n".join(informe))


if __name__ == "__main__":
    main()
