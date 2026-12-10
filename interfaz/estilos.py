"""Estilos y piezas visuales propias de la interfaz.

Aquí solo hay CSS y textos fijos de la interfaz. El CSS se inserta con st.html
en un bloque aparte; nunca se mezcla con texto del modelo ni con datos de la
base. Esos se muestran con st.markdown (sin unsafe_allow_html), st.text o tablas,
y se escapan con escapar_md cuando van dentro de etiquetas o tarjetas.

Las tarjetas son st.container(key=...) y se estilizan con la clase que Streamlit
les asigna: .st-key-<key>. Prefijos usados:
    tarjeta-*          tarjeta blanca
    kpi-<tono>-*       tarjeta pastel (durazno, celeste, lila, menta, gris)
    oscura-*           tarjeta negra destacada
    valor-*            número grande dentro de una tarjeta
    flecha-*           botón circular negro con flecha
"""

from __future__ import annotations

import re
from html import escape

import plotly.graph_objects as go
import streamlit as st

# Serie de cada tipo de alerta: mismo tono que su tarjeta pastel.
# Paleta validada (skill de visualización): pasa banda de luminosidad, croma y
# separación para daltonismo en pares adyacentes. El contraste bajo de naranja y
# aqua se compensa con leyenda, valores al pasar el cursor y tabla de detalle.
SERIE = {"celeste": "#257de0", "durazno": "#f47230", "lila": "#6a4ce2", "menta": "#00b894"}
TONOS = {"durazno": "#fde4d0", "celeste": "#dbe7ff", "lila": "#e8e2fb", "menta": "#d6f3e5", "gris": "#e6e8ec"}
FUENTE = "Manrope, 'Segoe UI', sans-serif"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');
:root {
  --ayni-fondo: #f2f3f5;
  --ayni-negro: #111318;
  --ayni-texto-2: #6b7280;
  --ayni-sombra: 0 1px 2px rgba(17, 19, 24, .03), 0 14px 36px -18px rgba(17, 19, 24, .16);
}
/* ---------- Base ---------- */
[data-testid="stApp"], [data-testid="stMain"], [data-testid="stBottom"] > div,
[data-testid="stHeader"] { background: var(--ayni-fondo); }
.block-container { padding-top: 5.2rem; padding-bottom: 7rem; max-width: 1280px; }
h1, h2, h3, h4 { font-weight: 700 !important; letter-spacing: -.02em; }
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] { display: none; }

/* ---------- Navegación superior en pastillas ---------- */
[data-testid="stHeader"] { height: 4.4rem; }
[data-testid="stTopNavLinkContainer"], [data-testid="stNavSection"] { gap: .35rem; }
[data-testid="stTopNavLink"] {
  border-radius: 999px !important; padding: .55rem 1.15rem !important; background: #ffffff;
  box-shadow: var(--ayni-sombra);
}
[data-testid="stTopNavLink"] span { font-weight: 600; color: #374151; }
[data-testid="stTopNavLink"]:hover { background: #e9ebef; }
[data-testid="stTopNavLink"][aria-current="page"] { background: var(--ayni-negro) !important; }
[data-testid="stTopNavLink"][aria-current="page"] span { color: #ffffff !important; }

/* ---------- Encabezado de página ---------- */
.ayni-encabezado { display: flex; justify-content: space-between; align-items: flex-end; gap: 1.5rem;
  flex-wrap: wrap; margin: 0 0 .6rem 0; }
.ayni-encabezado h1 { font-size: 2.6rem; font-weight: 700; letter-spacing: -.035em; color: var(--ayni-negro);
  margin: .55rem 0 .2rem 0; padding: 0; line-height: 1.1; }
.ayni-encabezado p { color: var(--ayni-texto-2); margin: 0; font-size: 1rem; max-width: 46rem; }
.ayni-chip { display: inline-flex; align-items: center; gap: .45rem; padding: .32rem .85rem;
  border-radius: 999px; background: #ffffff; font-size: .78rem; font-weight: 600; color: #4b5563; }
.ayni-chip::before { content: ""; width: .5rem; height: .5rem; border-radius: 50%; background: #2563eb; }
.ayni-servicios { display: flex; gap: .4rem; flex-wrap: wrap; }
.ayni-servicio { display: inline-flex; align-items: center; gap: .4rem; padding: .42rem .9rem;
  border-radius: 999px; background: #ffffff; font-size: .8rem; font-weight: 600; color: #374151; }
.ayni-servicio i { width: .5rem; height: .5rem; border-radius: 50%; background: #10b981; display: inline-block; }
.ayni-servicio.fecha { background: var(--ayni-negro); color: #ffffff; }

/* ---------- Tarjetas ---------- */
[class*="st-key-tarjeta"], [class*="st-key-kpi-"], [class*="st-key-oscura"] {
  border-radius: 24px; padding: 1.35rem 1.45rem 1.4rem; box-shadow: var(--ayni-sombra); border: none;
}
[class*="st-key-tarjeta"] { background: #ffffff; }
[class*="st-key-kpi-"] { min-height: 168px; justify-content: space-between; box-shadow: none; }
[class*="st-key-kpi-durazno"] { background: #fde4d0; }
[class*="st-key-kpi-celeste"] { background: #dbe7ff; }
[class*="st-key-kpi-lila"] { background: #e8e2fb; }
[class*="st-key-kpi-menta"] { background: #d6f3e5; }
[class*="st-key-kpi-gris"] { background: #e6e8ec; }
[class*="st-key-kpi-"] p { color: #1f2937; }
[class*="st-key-kpi-"] [data-testid="stCaptionContainer"] p { color: rgba(31, 41, 55, .62); }
[class*="st-key-oscura"] { background: var(--ayni-negro);
  background-image: radial-gradient(60% 80% at 100% 0%, rgba(99, 102, 241, .35), transparent 70%),
                    radial-gradient(50% 70% at 0% 100%, rgba(16, 185, 129, .18), transparent 70%); }
[class*="st-key-oscura"] p, [class*="st-key-oscura"] li, [class*="st-key-oscura"] strong { color: #ffffff; }
[class*="st-key-oscura"] [data-testid="stCaptionContainer"] p { color: rgba(255, 255, 255, .62); }
[class*="st-key-oscura"] button { background: #ffffff; color: var(--ayni-negro); border: none; }
[class*="st-key-oscura"] button p { color: var(--ayni-negro); font-weight: 700; }
[class*="st-key-oscura"] button:hover { background: #dbe7ff; }
/* Número grande */
[class*="st-key-valor"] p { font-size: 2.9rem; font-weight: 700; letter-spacing: -.04em; line-height: 1;
  margin: 0; }
[class*="st-key-valor-xl"] p { font-size: 3.6rem; }
/* Botón circular negro con flecha */
[class*="st-key-flecha"] button {
  width: 46px; height: 46px; min-height: 46px; padding: 0; border-radius: 50% !important;
  background: var(--ayni-negro); color: #ffffff; border: none;
}
[class*="st-key-flecha"] button:hover { background: #2563eb; color: #ffffff; }
[class*="st-key-flecha"] button span { color: #ffffff; }

/* ---------- Tarjeta de bienvenida ---------- */
.ayni-hero { position: relative; overflow: hidden; border-radius: 28px; padding: 2.6rem 2.4rem 2.2rem;
  box-shadow: var(--ayni-sombra);
  background:
    radial-gradient(38% 70% at 0% 100%, rgba(187, 247, 208, .75), transparent 70%),
    radial-gradient(30% 60% at 52% 118%, rgba(165, 243, 252, .7), transparent 70%),
    radial-gradient(34% 70% at 100% 90%, rgba(196, 181, 253, .75), transparent 70%),
    radial-gradient(26% 50% at 100% 0%, rgba(254, 205, 211, .75), transparent 70%), #ffffff; }
.ayni-hero h2 { font-family: Georgia, "Times New Roman", serif !important; font-weight: 400 !important;
  font-size: 2.4rem; color: #4b5563; letter-spacing: -.02em; margin: 0 0 .45rem 0; padding: 0; }
.ayni-hero p { color: var(--ayni-texto-2); margin: 0; font-size: 1rem; max-width: 40rem; }

/* ---------- Píldoras de ejemplos ---------- */
[class*="st-key-pildoras"] button { border-radius: 999px; background: #f2f3f5; border: none;
  padding: .3rem .95rem; min-height: 2.2rem; color: #1f2937; }
[class*="st-key-pildoras"] button:hover { background: #e6e8ec; color: var(--ayni-negro); }
[class*="st-key-pildoras-ataques"] button, [class*="st-key-pildoras-menu-ataques"] button { background: #fff1ee; }

/* ---------- Chat ---------- */
[data-testid="stChatMessage"] { background: #e9f6ef; border: none; border-radius: 24px 24px 24px 8px;
  padding: 1.05rem 1.3rem; margin-bottom: .8rem; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  background: #ffffff; border-radius: 24px 24px 8px 24px; box-shadow: var(--ayni-sombra); }
[data-testid="stChatInput"] { border-radius: 28px; box-shadow: var(--ayni-sombra); border: none; }
[data-testid="stChatMessage"] [data-testid="stExpander"] details { background: rgba(255, 255, 255, .7);
  border: none; border-radius: 16px; }
[class*="st-key-fuente"] { background: #f7f8fa; border-radius: 16px; padding: .8rem .95rem; }
/* Historial */
[class*="st-key-historial"] button { justify-content: flex-start; text-align: left; border-radius: 16px;
  background: #f2f3f5; border: none; padding: .55rem .8rem; min-height: 0; width: 100%; }
[class*="st-key-historial"] button p { font-size: .86rem; line-height: 1.35; white-space: normal; }
[class*="st-key-historial"] button:hover { background: #e6e8ec; }

/* ---------- Otros ---------- */
[data-testid="stExpander"] details { border-radius: 16px; }
[data-testid="stDataFrame"] { border-radius: 16px; overflow: hidden; }
</style>
"""

_MARKDOWN_ESPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~:$])")


def aplicar_estilos() -> None:
    st.html(CSS)


def escapar_md(texto: object) -> str:
    """Escapa la sintaxis de Markdown y de Streamlit (:color[...], $...$) de un texto externo."""
    return _MARKDOWN_ESPECIAL.sub(r"\\\1", str(texto))


def encabezado(titulo: str, subtitulo: str, etiqueta: str, hoy: str | None = None) -> None:
    """Encabezado de página. A la derecha, el estado de los servicios y la fecha de referencia."""
    derecha = ""
    if hoy:
        derecha = ('<div class="ayni-servicios">'
                   '<span class="ayni-servicio"><i></i>Azure OpenAI</span>'
                   '<span class="ayni-servicio"><i></i>SQL Server</span>'
                   f'<span class="ayni-servicio fecha">Ref. {escape(hoy)}</span></div>')
    st.html(
        '<div class="ayni-encabezado"><div>'
        f'<span class="ayni-chip">{escape(etiqueta)}</span>'
        f"<h1>{escape(titulo)}</h1><p>{escape(subtitulo)}</p></div>{derecha}</div>"
    )


def bienvenida(titulo: str, texto: str) -> None:
    st.html(f'<div class="ayni-hero"><h2>{escape(titulo)}</h2><p>{escape(texto)}</p></div>')


def insignia(texto: str, color: str, icono: str = "") -> str:
    """Chip de Streamlit (:color-badge[...]); el texto se escapa."""
    contenido = f"{icono} {escapar_md(texto)}".strip()
    return f":{color}-badge[{contenido}]"


def kpi(clave: str, etiqueta: str, valor: str, tono: str, nota: str = "",
        flecha: str | None = None, xl: bool = False, pie: str = "") -> bool:
    """Tarjeta pastel con número grande y, opcionalmente, botón circular con flecha.

    Devuelve True si se pulsó la flecha. ``flecha`` es el texto de ayuda del botón;
    ``pie`` es un texto breve que va debajo del número.
    """
    pulsado = False
    with st.container(key=f"kpi-{tono}-{clave}", height="stretch"):
        with st.container(gap="xsmall"):
            st.markdown(f"**{escapar_md(etiqueta)}**")
            if nota:
                st.caption(escapar_md(nota))
        with st.container(gap="small"):
            with st.container(horizontal=True, vertical_alignment="bottom", horizontal_alignment="distribute"):
                with st.container(key=f"valor{'-xl' if xl else ''}-{clave}", width="content"):
                    st.markdown(escapar_md(valor))
                if flecha:
                    pulsado = st.button("", icon=":material/arrow_outward:", key=f"flecha-{clave}",
                                        help=flecha)
            if pie:
                st.caption(escapar_md(pie))
    return pulsado


def figura(fig: go.Figure, alto: int = 360) -> go.Figure:
    """Estilo común de los gráficos Plotly: fondo transparente, cuadrícula tenue, leyenda arriba."""
    fig.update_layout(
        height=alto, margin=dict(l=44, r=8, t=40, b=8), barcornerradius=10, bargap=0.42,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FUENTE, color="#4b5563", size=13),
        legend=dict(orientation="h", x=0, y=1.16, title=None, font=dict(size=12.5), traceorder="normal"),
        hoverlabel=dict(bgcolor="#111318", font_color="#ffffff", font_family=FUENTE, bordercolor="#111318"),
        xaxis=dict(showgrid=False, title=None, tickfont=dict(color="#374151", size=12.5)),
        yaxis=dict(showgrid=True, gridcolor="#eef0f3", zeroline=False, title=None, tickfont=dict(size=11.5),
                   automargin=True),
    )
    return fig


def mostrar_figura(fig: go.Figure, clave: str) -> None:
    st.plotly_chart(fig, key=clave, theme=None, width="stretch",
                    config={"displayModeBar": False, "responsive": True})
