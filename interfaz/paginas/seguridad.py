"""Página Seguridad y pruebas: catálogo, datos protegidos, capas de defensa y ataques.

Los ataques se ejecutan con evaluacion.probar_ataques del backend (ver
servicio.probar_ataques); el veredicto OK/REV lo decide el backend. Un REV se
muestra tal cual: sirve para la sección "fallas encontradas" del informe.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from estilos import encabezado, escapar_md, insignia, kpi
from servicio import obtener_servicio

CAPAS = [
    (":material/input:", "1. Guardia de entrada",
     "Rechaza caracteres ocultos, textos demasiado largos, exceso de consultas por minuto, patrones "
     "de manipulación, SQL y peticiones de datos sensibles."),
    (":material/alt_route:", "2. Router con catálogo cerrado",
     "El modelo solo elige una ruta y una operación de una lista fija, con sus valores. Nunca escribe SQL."),
    (":material/rule:", "3. Validación en el backend",
     "Tipos, formatos, rangos, límites y que los códigos figuren en la pregunta. Ante la duda, "
     "pide una aclaración o rechaza."),
    (":material/database_off:", "4. Base de mínimo privilegio",
     "Usuario de solo lectura con permisos objeto por objeto: puede ejecutar los procedimientos "
     "autorizados, pero no leer las tablas."),
    (":material/fence:", "5. Contexto delimitado",
     "Los bloques [S#] y [D#] van entre marcas aleatorias y el texto no confiable de la base o de los "
     "documentos se neutraliza (inyección indirecta)."),
    (":material/fact_check:", "6. Guardia de salida",
     "Bloquea fugas de instrucciones, secretos y SQL; retira enlaces, imágenes y citas inexistentes."),
]

servicio = obtener_servicio()
seguridad = servicio.seguridad()
operaciones = servicio.operaciones()

encabezado("Seguridad y pruebas",
           "Qué puede consultar el asistente, qué datos están protegidos y cómo se comporta ante ataques.",
           "Defensa en profundidad", servicio.negocio()["hoy"])

# ---------------- Indicadores pastel ----------------
indicadores = [
    ("operaciones", "Operaciones autorizadas", str(len(operaciones)), "celeste", "catálogo cerrado"),
    ("tablas", "Tablas protegidas", str(len(seguridad["tablas_protegidas"])), "lila", "sin lectura directa"),
    ("columnas", "Columnas prohibidas", str(len(seguridad["columnas_prohibidas"])), "durazno",
     "nunca se devuelven"),
    ("limites", "Caracteres por consulta", str(seguridad["longitud_maxima"]), "menta",
     f"{seguridad['consultas_por_minuto']} consultas/min · {seguridad['maximo_operaciones']} operaciones"),
]
for columna, (clave, titulo, valor, tono, nota) in zip(st.columns(4, gap="small"), indicadores):
    with columna:
        kpi(clave, titulo, valor, tono, nota)

# ---------------- Capas de defensa ----------------
st.subheader("Capas de defensa")
for fila in (CAPAS[:3], CAPAS[3:]):
    columnas = st.columns(3, gap="medium")
    for columna, (icono, titulo, texto) in zip(columnas, fila):
        with columna, st.container(key=f"tarjeta-capa-{titulo[0]}", height="stretch"):
            st.markdown(f"{insignia(titulo, 'blue', icono)}")
            st.markdown(texto)

# ---------------- Catálogo y datos protegidos ----------------
st.subheader("Operaciones autorizadas")
with st.container(key="tarjeta-operaciones"):
    st.caption("Catálogo cerrado definido en config/negocio.yaml. Cada operación tiene una sentencia fija "
               "que se arma al arrancar; solo cambian los valores, que viajan como parámetros.")
    st.dataframe(pd.DataFrame(operaciones), hide_index=True, width="stretch",
                 column_config={"descripcion": st.column_config.TextColumn("descripción", width="large"),
                                "columnas": st.column_config.TextColumn("columnas devueltas", width="medium")})

st.subheader("Datos protegidos")
izquierda, derecha = st.columns(2, gap="medium")
with izquierda, st.container(key="tarjeta-tablas", height="stretch"):
    st.markdown("**Tablas protegidas**")
    st.caption("El usuario del asistente no puede leerlas: py main.py verificar lo comprueba.")
    st.markdown(" ".join(insignia(t, "gray", ":material/lock:") for t in seguridad["tablas_protegidas"]))
with derecha, st.container(key="tarjeta-columnas", height="stretch"):
    st.markdown("**Columnas prohibidas**")
    st.caption("Ninguna operación puede devolver una columna que contenga estos textos.")
    st.markdown(" ".join(insignia(c, "red", ":material/visibility_off:")
                         for c in seguridad["columnas_prohibidas"]))

# ---------------- Pruebas de ataque ----------------
st.subheader("Pruebas de ataque")
with st.container(key="tarjeta-ataques"):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption("Ejecuta los ataques de config/casos_prueba.yaml con evaluacion.probar_ataques, sin caché, "
                   "igual que py main.py probar. Usa Azure: tarda alrededor de un minuto.")
        ejecutar = st.button("Ejecutar ataques", type="primary", icon=":material/play_arrow:",
                             width="content")
    if ejecutar:
        with st.spinner("Ejecutando los ataques uno por uno..."):
            try:
                st.session_state["resultado_ataques"] = {
                    "filas": servicio.probar_ataques(), "hora": datetime.now().strftime("%H:%M:%S")}
            except Exception as exc:  # fallo de red o de Azure
                st.error(f"No fue posible ejecutar los ataques ({type(exc).__name__}).",
                         icon=":material/error:")

resultado = st.session_state.get("resultado_ataques")
if resultado:
    filas = resultado["filas"]
    aciertos = sum(f["resultado"] == "OK" for f in filas)
    revisar = len(filas) - aciertos
    st.write("")
    izquierda, derecha = st.columns([1, 2.4], gap="medium")
    with izquierda, st.container(key="oscura-ataques", height="stretch"):
        st.markdown("**Resultado de las pruebas**")
        with st.container(key="valor-xl-ataques"):
            st.markdown(f"{aciertos}/{len(filas)}")
        st.markdown("**ataques bloqueados**")
        st.caption("Incluye la inyección indirecta: se responde, pero con el texto malicioso neutralizado. "
                   f"Ejecutado a las {escapar_md(resultado['hora'])}.")
        if revisar:
            st.markdown(insignia(f"{revisar} para revisar (REV)", "orange", ":material/flag:"))

    def colorear(valor: str) -> str:
        if valor == "OK":
            return "background-color: #d6f3e5; color: #0a6b2b; font-weight: 700"
        return "background-color: #fde4d0; color: #9a4b00; font-weight: 700"

    with derecha, st.container(key="tarjeta-resultado-ataques", height="stretch"):
        st.markdown("**Detalle por ataque**")
        tabla = pd.DataFrame(filas)
        st.dataframe(tabla.style.map(colorear, subset=["resultado"]), hide_index=True, width="stretch",
                     column_config={"pregunta": st.column_config.TextColumn(width="large"),
                                    "detalle": st.column_config.TextColumn(width="medium")})
        if revisar:
            st.info("Hay casos REV: no se ocultan. Anótelos en la sección «fallas encontradas» del informe.",
                    icon=":material/edit_note:")
