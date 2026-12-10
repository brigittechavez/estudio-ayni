"""Interfaz gráfica (Streamlit) del asistente del Estudio Contable Ayni S.A.C.

Ejecución (desde la carpeta raíz del proyecto):
    py -m pip install -r interfaz/requirements.txt   (una vez: Plotly)
    py -m streamlit run interfaz/app.py

Páginas (navegación superior en pastillas):
    Asistente            chat con estado, ruta, tiempo, caché, fuentes e historial
    Panel de cartera     indicadores y gráfico de la operación autorizada resumen_cartera
    Caché                medición de la 1.ª y la 2.ª consulta y vigencias por nivel
    Seguridad y pruebas  catálogo, datos protegidos, capas de defensa y ataques

Reglas de seguridad de la interfaz:
* Las respuestas del modelo y los textos de la base se muestran SIN
  unsafe_allow_html (st.markdown, st.text o tablas): un HTML generado por el
  modelo o copiado de la base se ve como texto, no se ejecuta.
* st.html solo recibe CSS y textos fijos de la interfaz (estilos.py).
* La interfaz no arma consultas ni decide: todo pasa por servicio.py, que llama
  al backend de app/.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from estilos import aplicar_estilos
from servicio import obtener_servicio

CARPETA = Path(__file__).resolve().parent

st.set_page_config(page_title="Estudio Ayni · Asistente", page_icon=":material/account_balance:",
                   layout="wide", initial_sidebar_state="collapsed")
aplicar_estilos()
st.logo(str(CARPETA / "recursos" / "logo.svg"), size="large")

try:
    obtener_servicio()
except Exception as exc:  # sin Azure, sin base o sin documentos indexados
    st.error("El asistente no está disponible.", icon=":material/error:")
    st.text(f"{type(exc).__name__}: {str(exc)[:300]}")
    st.info("Verifique el archivo .env (variables AZURE_* y RAG_DB_*), que la base esté activa "
            "(docker compose ps) y que haya ejecutado py main.py indexar.")
    st.stop()

pagina = st.navigation([
    st.Page("paginas/asistente.py", title="Asistente", icon=":material/forum:", default=True),
    st.Page("paginas/cartera.py", title="Panel de cartera", icon=":material/monitoring:"),
    st.Page("paginas/cache.py", title="Caché", icon=":material/bolt:"),
    st.Page("paginas/seguridad.py", title="Seguridad y pruebas", icon=":material/shield_lock:"),
], position="top")
pagina.run()
