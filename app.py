import json
import os
import urllib.request
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(
    page_title="Rappi | Disponibilidad de Tiendas", layout="wide"
)

CSV_PATH = (
    "resumen_dia_hora.csv"
    if os.path.exists("resumen_dia_hora.csv")
    else "export_app/resumen_dia_hora.csv"
)
JSON_PATH = (
    "contexto_chatbot.json"
    if os.path.exists("contexto_chatbot.json")
    else "export_app/contexto_chatbot.json"
)


@st.cache_data
def load_data(csv_file, json_file):
  df_h = pd.read_csv(csv_file)
  if "dia" in df_h.columns:
    df_h["dia"] = pd.to_datetime(df_h["dia"]).dt.date
  with open(json_file, "r", encoding="utf-8") as f:
    ctx = json.load(f)
  return df_h, ctx


try:
  df_hora, contexto = load_data(CSV_PATH, JSON_PATH)
except Exception as e:
  st.error(
      f"No se pudieron cargar los archivos de resumen ({CSV_PATH} /"
      f" {JSON_PATH}): {e}"
  )
  st.stop()

st.title("Dashboard de Disponibilidad de Tiendas — Rappi")
st.caption(
    "Métrica: synthetic_monitoring_visible_stores | Serie histórica y"
    " asistente semántico"
)

col_f1, col_f2, col_f3 = st.columns(3)
dias_disp = sorted(df_hora["dia"].unique()) if "dia" in df_hora.columns else []
with col_f1:
  dia_sel = st.multiselect(
      "Filtrar por día", options=dias_disp, default=dias_disp
  )
horas_disp = sorted(df_hora["hora"].unique()) if "hora" in df_hora.columns else []
with col_f2:
  hora_range = st.slider(
      "Rango de horas",
      min_value=int(min(horas_disp)) if horas_disp else 0,
      max_value=int(max(horas_disp)) if horas_disp else 23,
      value=(
          (int(min(horas_disp)), int(max(horas_disp))) if horas_disp else (0, 23)
      ),
  )
with col_f3:
  solo_alertas = st.checkbox("Solo alertas / desvíos negativos (z_hora < -1.5)")

df_filt = df_hora.copy()
if dia_sel and "dia" in df_filt.columns:
  df_filt = df_filt[df_filt["dia"].isin(dia_sel)]
if "hora" in df_filt.columns:
  df_filt = df_filt[
      (df_filt["hora"] >= hora_range[0]) & (df_filt["hora"] <= hora_range[1])
  ]
if solo_alertas and "z_hora" in df_filt.columns:
  df_filt = df_filt[df_filt["z_hora"] < -1.5]

global_info = contexto.get("resumen_global", [{}])[0]
top_caidas = contexto.get("top_caidas_vs_hora", [])

k1, k2, k3, k4 = st.columns(4)
k1.metric("Observaciones totales", f"{int(global_info.get('n_obs', 0)):,}")
k2.metric(
    "Promedio tiendas visibles", f"{float(global_info.get('media', 0)):,.0f}"
)
k3.metric("Mediana global", f"{float(global_info.get('mediana', 0)):,.0f}")
if top_caidas:
  peor = top_caidas[0]
  k4.metric(
      "Mayor caída vs. hora",
      f"{peor.get('dia')} {peor.get('hora')}:00",
      f"z = {peor.get('z_hora')}",
      delta_color="inverse",
  )
else:
  k4.metric("Mayor caída vs. hora", "N/A")

g1, g2 = st.columns(2)

with g1:
  if not df_filt.empty and {"dia", "hora", "prom_tiendas"}.issubset(
      df_filt.columns
  ):
    df_plot = df_filt.copy()
    df_plot["fecha_hora"] = pd.to_datetime(
        df_plot["dia"].astype(str)
        + " "
        + df_plot["hora"].astype(str).str.zfill(2)
        + ":00:00"
    )
    df_plot = df_plot.sort_values("fecha_hora")
    fig_line = px.line(
        df_plot,
        x="fecha_hora",
        y="prom_tiendas",
        title="Tiendas visibles promedio por día y hora",
        labels={
            "fecha_hora": "Fecha y hora",
            "prom_tiendas": "Promedio tiendas visibles",
        },
    )
    st.plotly_chart(fig_line, use_container_width=True)

with g2:
  res_hora_ctx = contexto.get("resumen_por_hora", [])
  if res_hora_ctx:
    df_rh = pd.DataFrame(res_hora_ctx)
    fig_bar = px.bar(
        df_rh,
        x="hora",
        y="prom_tiendas",
        title="Ciclo diario: promedio de tiendas visibles por hora",
        labels={
            "hora": "Hora del día",
            "prom_tiendas": "Promedio tiendas visibles",
        },
    )
    st.plotly_chart(fig_bar, use_container_width=True)

st.subheader("Detalle de franjas y desvíos")
st.dataframe(df_filt, use_container_width=True, height=240)

st.divider()
st.subheader("Asistente Semántico sobre Disponibilidad")


def respuesta_local_json(pregunta: str, ctx: dict) -> str:
  q = pregunta.lower()
  g = ctx.get("resumen_global", [{}])[0]
  por_h = ctx.get("resumen_por_hora", [])
  caidas = ctx.get("top_caidas_vs_hora", [])

  if por_h and (
      "pico" in q
      or "máx" in q
      or "max" in q
      or ("hora" in q and ("más" in q or "mas" in q or "alta" in q))
  ):
    mejor = max(por_h, key=lambda x: x.get("prom_tiendas", 0))
    return (
        f"La hora con mayor promedio de tiendas visibles es las"
        f" **{mejor.get('hora')}:00**, con **~{mejor.get('prom_tiendas', 0):,.0f}**"
        " tiendas."
    )

  if caidas and (
      "caída" in q
      or "caida" in q
      or "alerta" in q
      or "anomal" in q
      or "baja" in q
      or "peor" in q
  ):
    peor = caidas[0]
    resumen_top = "\n".join([
        f"- **{c.get('dia')} {c.get('hora')}:00**: promedio"
        f" {c.get('prom_tiendas', 0):,.0f} vs base"
        f" {c.get('base_hora_prom', 0):,.0f} (`z_hora = {c.get('z_hora')}`)"
        for c in caidas[:3]
    ])
    return (
        "El desvío negativo más marcado frente a su hora habitual ocurrió el"
        f" **{peor.get('dia')} a las {peor.get('hora')}:00** (`z_hora ="
        f" {peor.get('z_hora')}`). Principales caídas registradas:\n{resumen_top}"
    )

  return (
      f"El dataset consolida **{int(g.get('n_obs', 0)):,}** observaciones en"
      f" **{int(g.get('n_timestamps_unicos', 0)):,}** timestamps únicos,"
      f" con media de **~{float(g.get('media', 0)):,.0f}**, mediana de"
      f" **~{float(g.get('mediana', 0)):,.0f}**, mínimo de"
      f" **{float(g.get('minimo', 0)):,.0f}** y máximo de"
      f" **~{float(g.get('maximo', 0)):,.0f}**."
  )


def consultar_chatbot(pregunta: str, ctx: dict) -> str:
  api_key = os.environ.get("OPENAI_API_KEY", "").strip()
  if not api_key:
    return respuesta_local_json(pregunta, ctx)

  system_msg = (
      "Eres un asistente analítico sobre disponibilidad de tiendas en Rappi"
      " (synthetic_monitoring_visible_stores). Responde en español, claro y"
      " solo con base en este JSON. Si un dato no está en el JSON, indícalo"
      f" sin inventar.\nJSON:\n{json.dumps(ctx, ensure_ascii=False)}"
  )
  payload = {
      "model": "gpt-4o-mini",
      "messages": [
          {"role": "system", "content": system_msg},
          {"role": "user", "content": pregunta},
      ],
      "temperature": 0.2,
  }
  try:
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
      data = json.loads(resp.read().decode("utf-8"))
      return data["choices"][0]["message"]["content"]
  except Exception:
    return respuesta_local_json(pregunta, ctx)


if "mensajes" not in st.session_state:
  st.session_state.mensajes = [{
      "role": "assistant",
      "content": (
          "Hola, pregúntame por el comportamiento horario, el promedio o las"
          " caídas detectadas en la disponibilidad de tiendas."
      ),
  }]

for m in st.session_state.mensajes:
  with st.chat_message(m["role"]):
    st.markdown(m["content"])

prompt_usuario = st.chat_input(
    "Ej.: ¿Cuál es la hora pico o cuál fue la caída más fuerte?"
)
if prompt_usuario:
  st.session_state.mensajes.append({"role": "user", "content": prompt_usuario})
  with st.chat_message("user"):
    st.markdown(prompt_usuario)

  respuesta = consultar_chatbot(prompt_usuario, contexto)
  st.session_state.mensajes.append({"role": "assistant", "content": respuesta})
  with st.chat_message("assistant"):
    st.markdown(respuesta)
    
