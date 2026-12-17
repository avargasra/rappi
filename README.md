# Dashboard de Disponibilidad de Tiendas — Rappi

Dashboard interactivo y asistente semántico para monitorear la disponibilidad de tiendas visibles (`synthetic_monitoring_visible_stores`, del 1 al 11 de febrero de 2026; 69,128 observaciones), identificar anomalías horarias (`z_hora < -1.5`) y comparar el desempeño diario.

## App 
Puedes explorar el dashboard desplegado en Railway aquí:
**[https://rappi-production-ef484648.up.railway.app/](https://rappi-production-ef484648.up.railway.app/)**

## Hallazgos
- **Ciclo diario:** Pico promedio de tiendas visibles alrededor de las 17:00.
- **Día más inestable:** 2026-02-02 (menor promedio diario y mayor acumulación de horas en alerta).
- **Mayor caída puntual:** 2026-02-10 a las 15:00 (`z_hora = -2.12`).

## Estructura del repositorio
- `app.py`: Aplicación principal en Streamlit con gráficos interactivos en Plotly, ranking global de días y chatbot de consultas puntuales.
- `resumen_dia_hora.csv`: Dataset precalculado por día y hora (`prom_tiendas`, `med_tiendas`, `z_hora`, alertas).
- `contexto_chatbot.json`: Resumen estructurado que alimenta al asistente para garantizar respuestas rápidas y verificables.
- `requirements.txt`: Dependencias de Python necesarias para el despliegue.

## Ejecución local
```bash
git clone [https://github.com/avargasra/rappi.git](https://github.com/avargasra/rappi.git)
cd rappi
pip install -r requirements.txt
streamlit run app.py
