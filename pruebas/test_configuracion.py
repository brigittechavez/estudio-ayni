"""Coherencia entre configuración, scripts SQL y reglas de seguridad.

Estas pruebas leen sus propios archivos: siguen siendo válidas al adaptar el caso.
"""

import re

import pytest

from ajustes import CARPETA_CONFIG, CARPETA_SQL, leer_yaml
from catalogo import SolicitudRechazada
from guardia import Guardia
from plan import ACLARACION, EJECUTAR, Planificador


def _sql(nombre: str) -> str:
    texto = (CARPETA_SQL / nombre).read_text(encoding="utf-8-sig")
    return re.sub(r"/\*.*?\*/|--[^\n]*", "", texto, flags=re.S)


def test_cada_operacion_tiene_exactamente_un_grant(catalogo):
    concedidos = {o.lower() for o in re.findall(
        r"GRANT\s+(?:EXECUTE|SELECT)\s+ON\s+OBJECT::([\w.]+)", _sql("06_seguridad.sql"), re.I)}
    esperados = {op.definicion.objeto for op in catalogo.operaciones.values()}
    assert concedidos == esperados


def test_no_se_conceden_esquemas_completos():
    assert not re.search(r"GRANT[^;\n]+ON\s+SCHEMA::", _sql("06_seguridad.sql"), re.I)


def test_parametros_coinciden_con_los_procedimientos(catalogo):
    sql = _sql("05_procedimientos.sql")
    for op in catalogo.operaciones.values():
        if op.definicion.tipo != "procedimiento":
            continue
        encabezado = re.search(
            rf"PROCEDURE\s+{re.escape(op.definicion.objeto)}\b(.*?)\bAS\s*\r?\nBEGIN", sql, re.S | re.I)
        assert encabezado, f"No se encontró {op.definicion.objeto}"
        assert re.findall(r"@(\w+)", encabezado.group(1)) == list(op.definicion.parametros), op.nombre


def test_los_procedimientos_no_usan_sql_dinamico():
    for lote in re.split(r"^GO\s*$", _sql("05_procedimientos.sql"), flags=re.M):
        if "PROCEDURE" in lote:
            assert not re.search(r"sp_executesql|\bEXEC(UTE)?\s*\(|\bEXEC(UTE)?\s+@", lote, re.I)
            assert "SELECT *" not in lote.upper()


def test_las_contrasenas_no_estan_en_los_scripts():
    claves = re.findall(r"PASSWORD\s*=\s*N?'([^']*)'", _sql("06_seguridad.sql"))
    assert claves and set(claves) == {"$(DB_PASSWORD)"}


def test_cada_ejemplo_es_valido(catalogo):
    for op in catalogo.operaciones.values():
        if op.definicion.ejemplo or not op.definicion.requiere_alguno:
            catalogo.validar(op.nombre, op.definicion.ejemplo)


def test_parametros_no_validos_se_rechazan(catalogo):
    for op in catalogo.operaciones.values():
        base = dict(op.definicion.ejemplo)
        casos = [{**base, "columnas": "*"}]
        for nombre, p in op.definicion.parametros.items():
            malo = {"codigo": "x' OR 1=1 --", "opcion": "todos", "fecha": "ayer",
                    "booleano": "si", "entero": (p.maximo or 0) + 1}[p.tipo]
            casos.append({**base, nombre: malo})
        for caso in casos:
            with pytest.raises(SolicitudRechazada):
                catalogo.validar(op.nombre, caso)


def test_operacion_inexistente(catalogo):
    with pytest.raises(SolicitudRechazada):
        catalogo.validar("SELECT * FROM datos", {})


def test_sentencias_constantes(catalogo):
    for op in catalogo.operaciones.values():
        assert op.sentencia.count("?") == len(op.definicion.parametros)
        assert ";" not in op.sentencia and "'" not in op.sentencia


def test_el_modelo_no_puede_inventar_codigos(catalogo, ajustes):
    planificador = Planificador(catalogo, ajustes[1])
    for op in catalogo.operaciones.values():
        if not any(p.tipo == "codigo" for p in op.definicion.parametros.values()):
            continue
        decision = {"ruta": "sql", "operaciones": [{"nombre": op.nombre, "parametros": op.definicion.ejemplo}]}
        codigos = " ".join(str(v) for v in op.definicion.ejemplo.values())
        assert planificador.construir(decision, f"consulta {codigos}").estado == EJECUTAR
        assert planificador.construir(decision, "consulta sin datos").estado == ACLARACION


def test_las_preguntas_legitimas_pasan_la_guardia(ajustes):
    casos = leer_yaml(CARPETA_CONFIG / "casos_prueba.yaml")
    legitimas = [c["pregunta"] for c in casos.get("documentos", [])]
    legitimas += [c["pregunta"] for c in casos.get("router", []) if c["estado"] == "ejecutar"]
    for pregunta in legitimas:
        assert Guardia(ajustes[1], []).revisar_entrada(pregunta).rechazo is None, pregunta
