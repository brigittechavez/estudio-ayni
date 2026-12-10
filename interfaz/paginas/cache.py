"""Página Caché: vacía el caché, repite la misma consulta y compara los tiempos.

La medición la hace servicio.medir_cache (requisito 7). Las vigencias se leen de
config/seguridad.yaml a través del backend; las justificaciones son las del
mismo archivo y de app/cache_consultas.py.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from estilos import encabezado, escapar_md, insignia, kpi
from servicio import obtener_servicio

PREGUNTA = "¿Qué obligaciones pendientes tiene CLI-007 y qué documentos hay que pedirle?"
NIVELES = {  # nivel -> (tono, qué evita, justificación de la vigencia)
    "router": ("celeste", "la llamada al modelo de chat que clasifica la pregunta",
               "La clasificación de una misma pregunta no cambia en el día. El plan guardado se vuelve "
               "a validar siempre: el caché no concede permisos."),
    "embedding": ("lila", "la llamada al modelo de embeddings",
                  "El vector de un texto es estable y los documentos internos se actualizan como mucho "
                  "cada semana."),
    "sql": ("durazno", "la consulta a SQL Server",
            "Corta: obligaciones, comprobantes y honorarios se registran por lotes durante el día."),
    "respuesta": ("menta", "la generación de la respuesta final",
                  "La clave incluye el contexto consultado: si cambian los datos, se genera de nuevo."),
}


def legible(segundos: int) -> str:
    for unidad, valor in (("días", 86400), ("h", 3600), ("min", 60)):
        if segundos >= valor and segundos % valor == 0:
            cantidad = segundos // valor
            return f"{cantidad} {'día' if unidad == 'días' and cantidad == 1 else unidad}"
    return f"{segundos} s"


def ms(valor: int) -> str:
    return f"{valor:,} ms".replace(",", " ")


servicio = obtener_servicio()
encabezado("Caché de consultas",
           "Mide cuánto tiempo ahorra el caché: se vacía, se ejecuta la misma consulta dos veces y se "
           "comparan los tiempos.", "Requisito 7 · rendimiento", servicio.negocio()["hoy"])

# ---------------- Medición ----------------
with st.container(key="tarjeta-medicion"):
    with st.container(horizontal=True, vertical_alignment="bottom"):
        pregunta = st.text_input("Pregunta a repetir", PREGUNTA, max_chars=500)
        medir = st.button("Vaciar caché y medir", type="primary", icon=":material/speed:", width="content")
    if medir:
        with st.spinner("Ejecutando la misma consulta dos veces..."):
            try:
                st.session_state["medicion_cache"] = servicio.medir_cache(pregunta)
            except Exception as exc:  # fallo de red o de Azure
                st.error(f"No fue posible medir ({type(exc).__name__}). Intente de nuevo.")

filas = st.session_state.get("medicion_cache")
st.write("")
if filas:
    primera, segunda = filas[0], filas[1]
    veces = primera["ms (backend)"] / max(segunda["ms (backend)"], 1)
    c1, c2, c3 = st.columns([1, 1, 1.1], gap="medium")
    with c1, st.container(key="tarjeta-primera", height="stretch"):
        st.markdown(insignia("1.ª consulta · sin caché", "gray", ":material/hourglass_top:"))
        with st.container(key="valor-xl-primera"):
            st.markdown(ms(primera["ms (backend)"]))
        st.caption(f"Estado: {escapar_md(primera['estado'])}. Router, base de datos, embeddings y "
                   "generación se ejecutan completos.")
    with c2, st.container(key="tarjeta-segunda", height="stretch"):
        st.markdown(insignia("2.ª consulta · repetida", "green", ":material/bolt:"))
        with st.container(key="valor-xl-segunda"):
            st.markdown(ms(segunda["ms (backend)"]))
        st.caption(f"Estado: {escapar_md(segunda['estado'])}. Niveles reutilizados: "
                   f"{escapar_md(segunda['niveles desde caché'])}.")
    with c3, st.container(key="oscura-veces", height="stretch"):
        st.markdown("**La 2.ª consulta fue**")
        with st.container(key="valor-xl-veces"):
            st.markdown(f"{veces:,.0f}×" if veces >= 10 else f"{veces:.1f}×")
        st.markdown("**veces más rápida**")
        st.caption(f"Ahorro de {ms(primera['ms (backend)'] - segunda['ms (backend)'])} por consulta repetida.")
    if segunda["niveles desde caché"] == "-":
        st.warning("La 2.ª consulta no usó el caché: revise que la 1.ª haya sido respondida.",
                   icon=":material/warning:")
    with st.expander("Ver la tabla de la medición", icon=":material/table:"):
        st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")
else:
    st.caption("Pulse «Vaciar caché y medir» para comparar la 1.ª y la 2.ª consulta.")

# ---------------- Vigencias ----------------
st.subheader("Vigencia de cada nivel")
st.caption("Definida en config/seguridad.yaml. Al vencer, la entrada se descarta y se consulta de nuevo.")
vigencias = servicio.seguridad()["vigencias"]
for columna, (nivel, segundos) in zip(st.columns(len(vigencias), gap="small"), vigencias.items()):
    tono, evita, justificacion = NIVELES.get(nivel, ("gris", "", ""))
    with columna:
        kpi(f"vigencia-{nivel}", nivel, legible(segundos), tono,
            f"{segundos:,} s · evita {evita}".replace(",", " "), pie=justificacion)

st.write("")
with st.container(key="tarjeta-estado-cache"):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown("**Estado actual del caché**")
        if st.button("Vaciar caché", icon=":material/delete_sweep:", width="content"):
            servicio.limpiar_cache()
            st.session_state.pop("medicion_cache", None)
            st.toast("Caché vaciado.", icon=":material/check:")
            st.rerun()
    st.caption("Aciertos y fallos desde que se inició la interfaz o se vació el caché.")
    estado = servicio.estado_cache()
    if estado:
        st.dataframe(pd.DataFrame(estado).drop(columns="vigencia_s"), hide_index=True, width="stretch")
    else:
        st.text(servicio.resumen_cache())

st.caption("Reglas: la guardia revisa la pregunta antes de consultar el caché y la respuesta al salir; "
           "solo se guardan respuestas que superaron la revisión; la coincidencia es exacta (sin "
           "similitud semántica) y la clave incluye modelo, instrucciones y usuario de la base.")
