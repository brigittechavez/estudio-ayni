"""Página Panel de cartera: indicadores y gráficos por contador.

Los datos vienen de la operación autorizada resumen_cartera, ejecutada por el
backend (asistente.catalogo.validar + asistente.ejecutor.ejecutar, ver
servicio.resumen_cartera). La página no abre conexiones ni escribe SQL.
Los números se muestran con st.markdown sin HTML y en tablas.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from estilos import SERIE, encabezado, escapar_md, figura, kpi, mostrar_figura
from servicio import obtener_servicio

CLAVE = "panel_cartera"
NOMBRES = {
    "codigo_contador": "Contador",
    "clientes_a_cargo": "Clientes a cargo",
    "obligaciones_pendientes": "Obligaciones pendientes",
    "obligaciones_vencidas": "Obligaciones vencidas",
    "comprobantes_observados": "Comprobantes observados",
    "honorarios_vencidos": "Honorarios vencidos",
}
# columna -> (tarjeta, tono, nota)
INDICADORES = {
    "Clientes a cargo": ("Clientes en cartera", "gris", "MYPEs atendidas"),
    "Obligaciones pendientes": ("Obligaciones pendientes", "celeste", "por presentar, en plazo"),
    "Obligaciones vencidas": ("Obligaciones vencidas", "durazno", "fuera de plazo"),
    "Comprobantes observados": ("Comprobantes observados", "lila", "por subsanar"),
    "Honorarios vencidos": ("Honorarios vencidos", "menta", "pendientes de cobro"),
}
ALERTAS = [c for c, (_, tono, _) in INDICADORES.items() if tono in SERIE]
CRITICAS = ["Obligaciones vencidas", "Comprobantes observados", "Honorarios vencidos"]
PREGUNTA_CARTERA = "Muestra el resumen de la cartera por contador"


def entero(valor) -> str:
    return f"{int(valor):,}".replace(",", " ")


@st.dialog("Detalle por contador", width="large")
def detalle(columna: str, df: pd.DataFrame) -> None:
    titulo, tono, nota = INDICADORES[columna]
    st.markdown(f"**{escapar_md(titulo)}** · {escapar_md(nota)}")
    color = SERIE.get(tono, "#111318")
    fig = go.Figure(go.Bar(x=df["Contador"], y=df[columna], marker_color=color, text=df[columna],
                           textposition="outside", hovertemplate="%{x}: %{y}<extra></extra>"))
    mostrar_figura(figura(fig, 300).update_layout(showlegend=False), f"detalle-{columna}")
    st.dataframe(df[["Contador", columna]], hide_index=True, width="stretch")


servicio = obtener_servicio()
hoy = servicio.negocio()["hoy"]

encabezado("Panel de cartera", f"Situación de la cartera de MYPEs por contador al {hoy}.",
           "Operación autorizada · resumen_cartera", hoy)

with st.container(horizontal=True, vertical_alignment="center"):
    st.caption("Datos de la vista info.vw_resumen_cartera, leídos por el backend con el usuario de solo "
               "lectura. La interfaz no arma SQL.")
    actualizar = st.button("Actualizar", icon=":material/refresh:", width="content")

if actualizar or CLAVE not in st.session_state:
    try:
        with st.spinner("Consultando la cartera..."):
            st.session_state[CLAVE] = {"filas": servicio.resumen_cartera(),
                                       "hora": datetime.now().strftime("%H:%M:%S")}
    except Exception as exc:  # base caída o error del backend
        st.error(f"No fue posible leer la cartera ({type(exc).__name__}).", icon=":material/error:")
        st.stop()

panel = st.session_state[CLAVE]
df = pd.DataFrame(panel["filas"]).rename(columns=NOMBRES)
if df.empty:
    st.info("La operación no devolvió registros.")
    st.stop()

# ---------------- Indicadores pastel ----------------
for columna, (campo, (titulo, tono, nota)) in zip(st.columns(5, gap="small"), INDICADORES.items()):
    with columna:
        if kpi(campo.lower().replace(" ", "_"), titulo, entero(df[campo].sum()), tono, nota,
               flecha="Ver detalle por contador"):
            detalle(campo, df)

st.write("")

# ---------------- Gráfico y tarjeta destacada ----------------
izquierda, derecha = st.columns([2.1, 1], gap="medium")
with izquierda, st.container(key="tarjeta-alertas", height="stretch"):
    st.markdown("**Alertas por contador**")
    st.caption("Registros que requieren atención, apilados por tipo. Pase el cursor para ver cada valor.")
    fig = go.Figure()
    for campo in ALERTAS:
        fig.add_bar(x=df["Contador"], y=df[campo], name=campo, marker_color=SERIE[INDICADORES[campo][1]],
                    marker_line=dict(color="#ffffff", width=2),
                    hovertemplate="%{x} · " + campo + ": %{y}<extra></extra>")
    totales = df[ALERTAS].sum(axis=1)
    fig.add_scatter(x=df["Contador"], y=totales, mode="text", text=totales, textposition="top center",
                    textfont=dict(size=13, color="#111318"), showlegend=False, hoverinfo="skip")
    fig = figura(fig, 380).update_layout(barmode="stack")
    fig.update_yaxes(range=[0, float(totales.max()) * 1.15])
    mostrar_figura(fig, "grafico-alertas")

with derecha:
    criticas = df[CRITICAS].sum(axis=1)
    mayor = df.loc[criticas.idxmax()]
    with st.container(key="oscura-alertas", height="stretch"):
        st.markdown("**Alertas críticas**")
        st.caption("Obligaciones vencidas, comprobantes observados y honorarios vencidos.")
        with st.container(key="valor-xl-criticas"):
            st.markdown(entero(criticas.sum()))
        st.markdown("  \n".join(f"{escapar_md(c)}: **{entero(df[c].sum())}**" for c in CRITICAS))
        st.caption(f"Mayor carga: {escapar_md(mayor['Contador'])} con {entero(criticas.max())} alertas.")
        if st.button("Analizar con el asistente", icon=":material/arrow_outward:", width="stretch"):
            st.session_state["pregunta_externa"] = PREGUNTA_CARTERA
            st.switch_page("paginas/asistente.py")

st.write("")

# ---------------- Tabla ----------------
with st.container(key="tarjeta-tabla"):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown("**Detalle por contador**")
        st.caption(f"Actualizado a las {panel['hora']} · {len(df)} contadores")
    st.dataframe(
        df, hide_index=True, width="stretch",
        column_config={
            "Clientes a cargo": st.column_config.ProgressColumn(
                "Clientes a cargo", format="%d", min_value=0, max_value=int(df["Clientes a cargo"].max())),
            **{c: st.column_config.NumberColumn(c, format="%d") for c in ALERTAS},
        },
    )
