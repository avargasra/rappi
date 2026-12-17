# Disponibilidad de Tiendas — Rappi

Dashboard interactivo y asistente semántico construidos a partir de los resúmenes estadísticos de `synthetic_monitoring_visible_stores` procesados en R.

## Archivos principales
- `app.py`: interfaz web en Streamlit con filtros, KPIs, gráficos y chatbot.
- `requirements.txt`: dependencias de Python.
- `resumen_dia_hora.csv`: serie agregada por día y hora con `z_hora`.
- `contexto_chatbot.json`: resumen global, perfil horario y top caídas frente a la hora base.
