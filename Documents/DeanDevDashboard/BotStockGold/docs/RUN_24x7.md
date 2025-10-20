# Modo 24/7 con Ventanas de Trading y Checklist Matutino

## Variables clave (`.env`)
- `TRADING_WINDOW=REGULAR` &rarr; usa `EXTENDED` para 04:00–20:00 ET.
- `OFFHOURS_QUOTES_PERIOD_SEC=600` y `OFFHOURS_CANDLES_PERIOD_SEC=600` controlan el throttle fuera de mercado.
- `EXEC_DRY_RUN=true` mientras verifiques (cámbialo a `false` cuando quieras que envíe órdenes reales).
- `AUTO_NIGHTLY=true` mantiene el ciclo nocturno activo (retrain → tuner → shadow → auto-promote).

## Puesta en marcha
```bash
# 1) Asegura vistas auxiliares
python -m db.init_views

# 2) Scheduler 24/7 (deja este proceso persistente con tmux/screen/systemd)
python -m src.services.scheduler

# 3) UI de Panel (puede vivir en otro shell)
panel serve notebooks/panel_preview.py --autoreload --show --port 5006
```

## Cómo funciona
- Los servicios siguen corriendo 24/7. Fuera de la ventana configurada, las ingestas respetan el throttling y el guard evita enviar órdenes reales.
- El **Morning Checklist (Ops)** agrega una pestaña con indicadores verde/amarillo/rojo para revisar retrasos de datos, salud del modelo y estado del canary antes de abrir operación.
- Ajusta `RUNWIN` en tiempo real editando `.env` y reiniciando el scheduler para aplicar nuevos valores.
