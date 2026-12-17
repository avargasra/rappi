import json
import os
import re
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
    "Métrica: synthetic_monitoring_visible_stores | Serie histórica, ranking"
    " diario y asistente semántico"
)

col_f1, col_f2, col_f3 = st.columns(3)
dias_disp = sorted(df_hora["dia"].unique()) if "dia" in df_hora.columns else []
with col_f1:
  dia_sel = st.multiselect(
      "Filtrar por día", options=dias_disp, default=dias_disp
  )
horas_disp = (
    sorted([int(h) for h in df_hora["hora"].unique()])
    if "hora" in df_hora.columns
    else []
)
min_h, max_h = (min(horas_disp), max(horas_disp)) if horas_disp else (0, 23)
with col_f2:
  if min_h < max_h:
    hora_range = st.slider(
        "Rango de horas",
        min_value=min_h,
        max_value=max_h,
        value=(min_h, max_h),
    )
  else:
    hora_range = (min_h, max_h)
    st.info(f"Única hora disponible: {min_h}:00")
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
    if len(df_filt) < 2:
      st.info(
          "Selecciona al menos 2 horas o días en los filtros para visualizar la"
          " línea de tendencia."
      )
    else:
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
  else:
    st.warning("No hay datos para los filtros seleccionados.")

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

# 2. RANKING DE DÍAS (Comparativo diario + alertas)
st.divider()
st.subheader("Ranking de días (Estabilidad y Alertas)")
if {"dia", "prom_tiendas"}.issubset(df_hora.columns):
  agg_dict = {
      "prom_diario": ("prom_tiendas", "mean"),
      "min_diario": ("prom_tiendas", "min"),
      "max_diario": ("prom_tiendas", "max"),
  }
  if "z_hora" in df_hora.columns:
    agg_dict["horas_en_alerta"] = ("z_hora", lambda s: int((s < -1.5).sum()))

  ranking_dias = (
      df_hora.groupby("dia", as_index=False)
      .agg(**agg_dict)
      .sort_values(
          by=["horas_en_alerta", "prom_diario"]
          if "horas_en_alerta" in agg_dict
          else ["prom_diario"],
          ascending=[False, True] if "horas_en_alerta" in agg_dict else [True],
      )
  )
  ranking_dias["prom_diario"] = ranking_dias["prom_diario"].round(0)
  ranking_dias["min_diario"] = ranking_dias["min_diario"].round(0)
  ranking_dias["max_diario"] = ranking_dias["max_diario"].round(0)

  r1, r2 = st.columns([1.2, 1])
  with r1:
    fig_rank = px.bar(
        ranking_dias.sort_values("prom_diario"),
        x="prom_diario",
        y=ranking_dias.sort_values("prom_diario")["dia"].astype(str),
        orientation="h",
        color="horas_en_alerta"
        if "horas_en_alerta" in ranking_dias.columns
        else None,
        color_continuous_scale="Reds",
        title="Promedio de tiendas visibles por día (color = horas en alerta)",
        labels={
            "prom_diario": "Promedio diario",
            "y": "Día",
            "horas_en_alerta": "Alertas",
        },
    )
    st.plotly_chart(fig_rank, use_container_width=True)
  with r2:
    st.dataframe(ranking_dias, use_container_width=True, height=300)
st.divider()
st.subheader("Mapa de calor: Día vs. Hora")
if {"dia", "hora", "prom_tiendas"}.issubset(df_hora.columns):
  pivot_heat = df_hora.pivot_table(
      index="dia",
      columns="hora",
      values="prom_tiendas",
      aggfunc="mean",
  ).sort_index()
  fig_heat = px.imshow(
      pivot_heat,
      aspect="auto",
      color_continuous_scale="Oranges",
      title="Promedio de tiendas visibles por día y hora",
      labels={"x": "Hora del día", "y": "Día", "color": "Promedio tiendas"},
  )
  st.plotly_chart(fig_heat, use_container_width=True)
st.subheader("Detalle de franjas y desvíos")
st.dataframe(df_filt, use_container_width=True, height=240)

# 3. CHATBOT CON FUNCTION CALLING + RESPALDO LOCAL
st.divider()
st.subheader("Asistente Semántico sobre Disponibilidad")


def _normalizar_fecha(fecha_str):
  return pd.to_datetime(str(fecha_str)).strftime("%Y-%m-%d")


def tool_resumen_dia(df, fecha):
  fecha_norm = _normalizar_fecha(fecha)
  sub = df[df["dia"].astype(str) == fecha_norm]
  if sub.empty:
    return {"error": f"Sin datos para {fecha_norm}"}
  return {
      "fecha": fecha_norm,
      "promedio": round(float(sub["prom_tiendas"].mean())),
      "minimo": round(float(sub["prom_tiendas"].min())),
      "maximo": round(float(sub["prom_tiendas"].max())),
      "horas_en_alerta": int((sub["z_hora"] < -1.5).sum()),
  }


def tool_valor_dia_hora(df, fecha, hora):
  fecha_norm = _normalizar_fecha(fecha)
  hora_int = int(hora)
  sub = df[(df["dia"].astype(str) == fecha_norm) & (df["hora"] == hora_int)]
  if sub.empty:
    return {"error": f"Sin datos para {fecha_norm} a las {hora_int}:00"}
  f = sub.iloc[0]
  return {
      "fecha": fecha_norm,
      "hora": hora_int,
      "prom_tiendas": round(float(f["prom_tiendas"])),
      "base_hora_prom": round(float(f["base_hora_prom"])),
      "z_hora": round(float(f["z_hora"]), 2),
      "n_obs": int(f["n_obs"]),
  }


def tool_top_caidas(df, n=5):
  n_int = max(1, min(int(n), 20))
  sub = df.nsmallest(n_int, "z_hora")[
      ["dia", "hora", "prom_tiendas", "base_hora_prom", "z_hora"]
  ].copy()
  sub["dia"] = sub["dia"].astype(str)
  return json.loads(sub.round(2).to_json(orient="records"))


FUNCIONES = {
    "resumen_dia": tool_resumen_dia,
    "valor_dia_hora": tool_valor_dia_hora,
    "top_caidas": tool_top_caidas,
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "resumen_dia",
            "description": (
                "Promedio, mínimo, máximo y horas en alerta de un día."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "fecha": {"type": "string", "description": "YYYY-MM-DD"}
                },
                "required": ["fecha"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "valor_dia_hora",
            "description": (
                "Tiendas visibles en un día y hora específicos, con su z_hora."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "fecha": {"type": "string", "description": "YYYY-MM-DD"},
                    "hora": {"type": "integer", "description": "0 a 23"},
                },
                "required": ["fecha", "hora"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "top_caidas",
            "description": (
                "Las n mayores caídas frente a la hora habitual (z_hora más"
                " bajo)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "n": {
                        "type": "integer",
                        "description": "Cantidad, por defecto 5",
                    }
                },
            },
        },
    },
]


def respuesta_local_json(pregunta: str, ctx: dict, df_h: pd.DataFrame) -> str:
  q = pregunta.lower()
  g = ctx.get("resumen_global", [{}])[0]
  por_h = ctx.get("resumen_por_hora", [])
  caidas = ctx.get("top_caidas_vs_hora", [])

  match_fecha = re.search(r"(202\d-\d{1,2}-\d{1,2})", q)
  match_hora = re.search(r"(?:a las|hora|las)\s*(\d{1,2})\b|(\d{1,2}):00", q)
  hora_buscada = None
  if match_hora:
    h_str = match_hora.group(1) or match_hora.group(2)
    h_val = int(h_str)
    if 0 <= h_val <= 23:
      hora_buscada = h_val

  if match_fecha and hora_buscada is not None and not df_h.empty:
    fecha_str = _normalizar_fecha(match_fecha.group(1))
    sub = df_h[
        (df_h["dia"].astype(str) == fecha_str) & (df_h["hora"] == hora_buscada)
    ]
    if not sub.empty:
      fila = sub.iloc[0]
      z_txt = (
          f" (`z_hora = {fila['z_hora']:.2f}`)"
          if "z_hora" in sub.columns
          else ""
      )
      return (
          f"El **{fecha_str} a las {hora_buscada:02d}:00**, el promedio de"
          f" tiendas visibles fue de **~{fila['prom_tiendas']:,.0f}**{z_txt}."
      )
    return (
        f"No encontré registros para el **{fecha_str} a las"
        f" {hora_buscada:02d}:00** en el resumen."
    )

  if match_fecha and not df_h.empty:
    fecha_str = _normalizar_fecha(match_fecha.group(1))
    sub = df_h[df_h["dia"].astype(str) == fecha_str]
    if not sub.empty:
      prom_d = sub["prom_tiendas"].mean()
      min_d = sub["prom_tiendas"].min()
      max_d = sub["prom_tiendas"].max()
      alertas_d = (
          int((sub["z_hora"] < -1.5).sum()) if "z_hora" in sub.columns else 0
      )
      return (
          f"Resumen del **{fecha_str}**: promedio de **~{prom_d:,.0f}** tiendas"
          f" (mín: {min_d:,.0f} | máx: {max_d:,.0f}) y **{alertas_d} hora(s) en"
          " alerta** (`z_hora < -1.5`)."
      )
    return f"No encontré datos para la fecha **{fecha_str}**."

  if (
      hora_buscada is not None
      and "pico" not in q
      and "más" not in q
      and "mas" not in q
      and not df_h.empty
  ):
    sub = df_h[df_h["hora"] == hora_buscada]
    if not sub.empty:
      prom_h = sub["prom_tiendas"].mean()
      min_row = sub.loc[sub["prom_tiendas"].idxmin()]
      return (
          f"A las **{hora_buscada:02d}:00**, el promedio histórico es de"
          f" **~{prom_h:,.0f}** tiendas visibles. El valor más bajo en esa hora"
          f" ocurrió el **{min_row['dia']}** ({min_row['prom_tiendas']:,.0f}"
          " tiendas)."
      )

  if por_h and (
      "pico" in q
      or "máx" in q
      or "max" in q
      or ("hora" in q and ("más" in q or "mas" in q or "alta" in q))
  ):
    mejor = max(por_h, key=lambda x: x.get("prom_tiendas", 0))
    return (
        "La hora con mayor promedio de tiendas visibles es las"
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
      f" **~{float(g.get('maximo', 0)):,.0f}**.\n\n*Puedes preguntarme por una"
      " fecha (ej. `2026-02-10`), una hora (ej. `a las 15:00`) o por las caídas"
      " más fuertes.*"
  )


def _llamar_openai(api_key, messages):
  payload = {
      "model": "gpt-4o-mini",
      "messages": messages,
      "tools": TOOLS,
      "temperature": 0.2,
  }
  req = urllib.request.Request(
      "https://api.openai.com/v1/chat/completions",
      data=json.dumps(payload).encode("utf-8"),
      headers={
          "Content-Type": "application/json",
          "Authorization": f"Bearer {api_key}",
      },
      method="POST",
  )
  with urllib.request.urlopen(req, timeout=30) as resp:
    return json.loads(resp.read().decode("utf-8"))


def consultar_chatbot(ctx, df_h, mensajes):
  """Devuelve (respuesta, modo). `mensajes` ya incluye la última pregunta."""
  pregunta = mensajes[-1]["content"]
  api_key = os.environ.get("OPENAI_API_KEY", "").strip()
  if not api_key:
    return (
        respuesta_local_json(pregunta, ctx, df_h),
        "reglas locales (sin API key)",
    )

  system_msg = (
      "Eres un asistente analítico sobre disponibilidad de tiendas en Rappi"
      " (synthetic_monitoring_visible_stores). Responde en español, breve y"
      " claro. Para datos de un día, una hora o las caídas, usa SIEMPRE las"
      " funciones; nunca inventes cifras. Si una función devuelve error, dilo."
      " Resumen global del dataset:\n"
      f"{json.dumps(ctx.get('resumen_global', []), ensure_ascii=False)}"
  )
  historial = [
      {"role": m["role"], "content": m["content"]} for m in mensajes[-7:]
  ]
  messages = [{"role": "system", "content": system_msg}] + historial

  try:
    for _ in range(4):
      data = _llamar_openai(api_key, messages)
      msg = data["choices"][0]["message"]
      if not msg.get("tool_calls"):
        return msg["content"], "OpenAI gpt-4o-mini + funciones"
      messages.append(msg)
      for tc in msg["tool_calls"]:
        args = json.loads(tc["function"]["arguments"] or "{}")
        try:
          result = FUNCIONES[tc["function"]["name"]](df_h, **args)
        except Exception as e:
          result = {"error": str(e)}
        messages.append({
            "role": "tool",
            "tool_call_id": tc["id"],
            "content": json.dumps(result, ensure_ascii=False),
        })
  except Exception:
    pass
  return (
      respuesta_local_json(pregunta, ctx, df_h),
      "reglas locales (falló OpenAI)",
  )


if "mensajes" not in st.session_state:
  st.session_state.mensajes = [{
      "role": "assistant",
      "content": (
          "Hola, pregúntame por el comportamiento horario, el promedio, las"
          " caídas detectadas, o por un **día/hora específico** (ej.: *¿Cómo"
          " estuvo el 2026-02-10 a las 15:00?*)."
      ),
  }]
if "modo_chat" not in st.session_state:
  st.session_state.modo_chat = None

for m in st.session_state.mensajes:
  with st.chat_message(m["role"]):
    st.markdown(m["content"])

prompt_usuario = st.chat_input(
    "Ej.: ¿Cómo estuvo el 2026-02-10? o ¿Qué pasa a las 15:00?"
)
if prompt_usuario:
  st.session_state.mensajes.append({"role": "user", "content": prompt_usuario})
  with st.chat_message("user"):
    st.markdown(prompt_usuario)

  respuesta, modo = consultar_chatbot(contexto, df_hora, st.session_state.mensajes)
  st.session_state.modo_chat = modo
  st.session_state.mensajes.append({"role": "assistant", "content": respuesta})
  with st.chat_message("assistant"):
    st.markdown(respuesta)

if st.session_state.modo_chat:
  st.caption(f"Modo de respuesta: {st.session_state.modo_chat}")
