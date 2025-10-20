import datetime as dt
import os
from pathlib import Path
from typing import Any, Dict, List

import sys

import pandas as pd
import panel as pn

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
from sqlalchemy import text

from db.supa import engine
from src.common.logging import setup_logger
from src.common.state import get_mode, set_mode
from src.ui.theme import apply_theme
try:
    from src.common.formatting import add_info_glyph_headers
except Exception:  # pragma: no cover - fallback runtime
    def add_info_glyph_headers(df, tips):
        return df

apply_theme(("plotly", "tabulator"))
log = setup_logger("panel.preview")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _query(sql: str, params: Dict[str, Any] | None = None) -> pd.DataFrame:
    with engine().begin() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def _style_table(widget: pn.widgets.Tabulator, layout: str = "fit_data_stretch") -> None:
    widget.sizing_mode = "stretch_width"
    try:
        widget.layout = layout
    except Exception:
        pass
    config = getattr(widget, "configuration", None)
    if config is not None:
        config = dict(config or {})
        config.setdefault("layout", layout)
        widget.configuration = config


def _style_tables(*widgets: pn.widgets.Tabulator, layout: str = "fit_data_stretch") -> None:
    for widget in widgets:
        _style_table(widget, layout=layout)


header_account_label: pn.pane.Markdown | None = None
header_equity_label: pn.pane.Markdown | None = None


def _format_currency(value: Any) -> str:
    try:
        return f"$ {float(value):,.2f}"
    except Exception:
        return str(value)


def _update_header_details(account: str | None = None, equity: Any | None = None) -> None:
    if account and header_account_label is not None:
        header_account_label.object = f"**Cuenta:** `{account}`"
    if equity is not None and header_equity_label is not None:
        header_equity_label.object = f"**Equidad:** **{_format_currency(equity)}**"


# ---------------------------------------------------------------------------
# Core data tabs (Cuenta, Quotes, Posiciones, Ordenes, Candles, Senales, Modelo)
# ---------------------------------------------------------------------------
account_table = pn.widgets.Tabulator(pagination="local", page_size=5)
quotes_table = pn.widgets.Tabulator(pagination="local", page_size=25)
positions_table = pn.widgets.Tabulator(pagination="local", page_size=20)
orders_table = pn.widgets.Tabulator(pagination="local", page_size=20)
candles_table = pn.widgets.Tabulator(pagination="local", page_size=30)
signals_table = pn.widgets.Tabulator(pagination="local", page_size=20)
model_table = pn.widgets.Tabulator(pagination="local", page_size=20)
exec_table = pn.widgets.Tabulator(pagination="local", page_size=20)

_style_tables(
    account_table,
    quotes_table,
    positions_table,
    orders_table,
    candles_table,
    signals_table,
    model_table,
    exec_table,
)

_SIGNALS_TIPS = {
    "mp_score": "Puntaje Master Pro (0-100). Umbral BUY/ADD/SELL en Estrategia/Params.",
    "intensity": "Fuerza de contexto: volumen/volatilidad. Bajo = mayor riesgo de falso arranque.",
    "rsi": "RSI(14). 50 neutral; >55 apoyo alcista, <45 bajista.",
    "macd_hist": "Histograma MACD (12,26,9). >0 momentum alcista; <0 bajista.",
}
signals_legend = pn.pane.Markdown(
    "##### Leyenda (Señales)\n"
    "- **MP_SCORE**: 0–100; compara con *BUY_T/ADD_T/SELL_T*.\n"
    "- **INTENSITY**: mezcla de rVOL y rango; bajo ⇒ filtra entradas.\n"
    "- **RSI/MACD_HIST**: confirmaciones de momentum.\n",
    margin=(0, 0, 8, 0),
)
signals_panel = pn.Column(signals_legend, signals_table, sizing_mode="stretch_width")

_MODEL_TIPS = {
    "river_p_up": "Prob. de subida (0–1) estimada por River.",
    "river_blended": "Score 0–100 del modelo (escalado).",
    "mp_score": "Master Pro actual (0–100).",
    "blended_score": "Mezcla entre modelo e indicador (go_hold_score).",
}
model_legend = pn.pane.Markdown(
    "##### Leyenda (Modelo)\n"
    "- **RIVER_P_UP**: probabilidad de subida (0–1).\n"
    "- **RIVER_BLENDED**: score 0–100 del modelo.\n"
    "- **BLENDED_SCORE**: fusión con MP_SCORE si aplica.\n",
    margin=(0, 0, 8, 0),
)
model_panel = pn.Column(model_legend, model_table, sizing_mode="stretch_width")

def refresh_core_tables() -> None:
    try:
        account_table.value = _query(
            """
            SELECT provider, account_id, currency, cash, equity, buying_power, status, updated_at
            FROM v_account_latest
            LIMIT 1
            """
        )
        df_account = account_table.value
        if isinstance(df_account, pd.DataFrame) and not df_account.empty:
            row = df_account.iloc[0]
            account_name = row.get("account_id") or row.get("provider") or os.getenv("ALPACA_ENV", "PAPER")
            _update_header_details(account_name, row.get("equity"))
        quotes_table.value = _query(
            """
            SELECT symbol, ts, last, bid, ask
            FROM v_quotes_latest
            ORDER BY symbol
            """
        )
        positions_table.value = _query(
            """
            SELECT symbol, qty, avg_price, last, unrealized_calc AS unrealized,
                   market_value_calc AS market_value, side, updated_at
            FROM v_positions_pnl
            ORDER BY market_value_calc DESC NULLS LAST
            """
        )
        orders_table.value = _query(
            """
            SELECT broker_order_id, symbol, side, qty, type, limit_price, stop_price,
                   status, submitted_at, filled_at
            FROM v_orders_recent
            ORDER BY submitted_at DESC NULLS LAST
            LIMIT 50
            """
        )
        candles_table.value = _query(
            """
            SELECT symbol, timeframe, ts, open, high, low, close, volume, provider
            FROM v_candles_latest
            ORDER BY symbol, timeframe
            """
        )
        signals_df = _query(
            """
            SELECT s.symbol, s.ts, s.signal, s.reason,
                   (s.payload->>'mp_score') AS mp_score,
                   (s.payload->'features'->>'EMAfast') AS ema_fast,
                   (s.payload->'features'->>'EMAslow') AS ema_slow,
                   (s.payload->'features'->>'rsi') AS rsi,
                   (s.payload->'features'->>'macd_hist') AS macd_hist,
                   (s.payload->'features'->>'intensity') AS intensity
            FROM signals s
            WHERE (s.symbol, s.ts) IN (
                SELECT symbol, MAX(ts) FROM signals GROUP BY symbol
            )
            ORDER BY s.symbol
            """
        )
        signals_table.value = add_info_glyph_headers(signals_df, _SIGNALS_TIPS)
        model_df = _query(
            """
            SELECT i.symbol, i.ts, i.go_hold_score AS blended_score,
                   (i.raw->>'river_p_up') AS river_p_up,
                   (i.raw->>'river_blended') AS river_blended,
                   (i.raw->>'mp_score') AS mp_score,
                   COALESCE(i.master_score, 0) AS master_score
            FROM indicators i
            WHERE (i.symbol, i.ts) IN (
                SELECT symbol, MAX(ts) FROM indicators GROUP BY symbol
            )
            ORDER BY i.symbol
            """
        )
        model_table.value = add_info_glyph_headers(model_df, _MODEL_TIPS)
        exec_table.value = _query(
            """
            SELECT symbol, ts, side, price, qty, tp, sl, reason, created_at
            FROM exec_plans
            ORDER BY created_at DESC
            LIMIT 100
            """
        )
    except Exception as exc:  # pragma: no cover - visual diagnostics
        log.exception("Error refrescando core tables: %s", exc)


# ---------------------------------------------------------------------------
# Riesgo tab
# ---------------------------------------------------------------------------
risk_symbol_table = pn.widgets.Tabulator(pagination="local", page_size=20)
risk_sector_table = pn.widgets.Tabulator(pagination="local", page_size=20)
risk_pnl_table = pn.widgets.Tabulator(pagination="local", page_size=10)
risk_cooldown_table = pn.widgets.Tabulator(pagination="local", page_size=20)


def refresh_risk_tables() -> None:
    try:
        risk_symbol_table.value = _query(
            "SELECT symbol, qty, notional FROM v_exposure_by_symbol ORDER BY notional DESC NULLS LAST"
        )
        risk_sector_table.value = _query(
            "SELECT sector, notional FROM v_exposure_by_sector ORDER BY notional DESC NULLS LAST"
        )
        risk_pnl_table.value = _query("SELECT equity_now, equity_open, pnl_abs, pnl_pct FROM v_pnl_today")
        risk_cooldown_table.value = _query(
            "SELECT symbol, until, reason, created_at FROM cooldowns ORDER BY until DESC"
        )
    except Exception as exc:  # pragma: no cover
        log.exception("Error refrescando tablas de riesgo: %s", exc)


risk_tabs = pn.Tabs(
    ("Por simbolo", risk_symbol_table),
    ("Por sector", risk_sector_table),
    ("PnL hoy", risk_pnl_table),
    ("Cooldowns", risk_cooldown_table),
)

risk_limits_global_pane = pn.pane.DataFrame(_query("SELECT * FROM risk_limits_global"), height=320)
risk_limits_symbol_tbl = pn.widgets.Tabulator(pagination="local", page_size=15)
risk_limits_sector_tbl = pn.widgets.Tabulator(pagination="local", page_size=15)
risk_templates_tbl = pn.widgets.Tabulator(pagination="local", page_size=10)
btn_reload_risk = pn.widgets.Button(name="Refrescar limites", button_type="primary")
btn_reset_kill = pn.widgets.Button(name="Reset kill-switches", button_type="warning")


def _load_risk_limits_tables() -> None:
    try:
        with engine().begin() as conn:
            glob_df = pd.read_sql(
                text(
                    """
                    SELECT scope, max_gross_exposure, max_symbol_weight, max_sector_weight,
                           daily_loss_limit, weekly_loss_limit, max_open_positions, updated_at
                    FROM risk_limits_global
                    ORDER BY scope
                    """
                ),
                conn,
            )
            sym_df = pd.read_sql(
                text(
                    """
                    SELECT symbol, max_weight, max_positions, cooldown_min, enabled, updated_at
                    FROM risk_limits_symbol
                    ORDER BY symbol
                    """
                ),
                conn,
            )
            sec_df = pd.read_sql(
                text(
                    """
                    SELECT sector, max_weight, enabled, updated_at
                    FROM risk_limits_sector
                    ORDER BY sector
                    """
                ),
                conn,
            )
            tpl_df = pd.read_sql(
                text(
                    """
                    SELECT name, rr, stop_atr, trail_atr, pyramid_steps, pyramid_step_rr, enabled, updated_at
                    FROM risk_templates
                    ORDER BY name
                    """
                ),
                conn,
            )
    except Exception as exc:  # pragma: no cover - dashboard
        log.exception("Error cargando limites avanzados de riesgo: %s", exc)
        glob_df = pd.DataFrame()
        sym_df = pd.DataFrame()
        sec_df = pd.DataFrame()
        tpl_df = pd.DataFrame()

    risk_limits_global_pane.object = glob_df
    risk_limits_symbol_tbl.value = sym_df
    risk_limits_sector_tbl.value = sec_df
    risk_templates_tbl.value = tpl_df


def _reset_killswitches(_: Any = None) -> None:
    try:
        from src.risk.runtime import reset_killswitches as _reset

        _reset()
        pn.state.notifications.success("Kill-switches reseteados.")
    except Exception as exc:  # pragma: no cover - dashboard
        log.exception("Error reseteando kill-switches: %s", exc)
        pn.state.notifications.error("No se pudieron resetear los kill-switches.")


btn_reload_risk.on_click(lambda *_: _load_risk_limits_tables())
btn_reset_kill.on_click(_reset_killswitches)

risk_limits_panel = pn.Column(
    pn.pane.Markdown("### Limites globales (solo lectura)"),
    risk_limits_global_pane,
    pn.Row(btn_reload_risk, btn_reset_kill),
    pn.pane.Markdown("### Limites por simbolo"),
    risk_limits_symbol_tbl,
    pn.pane.Markdown("### Limites por sector"),
    risk_limits_sector_tbl,
    pn.pane.Markdown("### Plantillas de riesgo"),
    risk_templates_tbl,
)


# ---------------------------------------------------------------------------
# Estrategia / Params editing
# ---------------------------------------------------------------------------
params_table = pn.widgets.Tabulator(pagination="local", page_size=50, selectable=True, editors={'val': 'textarea'})
save_params_button = pn.widgets.Button(name="Guardar cambios", button_type="primary")


def refresh_params_table() -> None:
    try:
        params_table.value = _query("SELECT scope, key, val, updated_at FROM v_strategy_params")
    except Exception as exc:
        log.exception("Error refrescando strategy_params: %s", exc)


def save_params(_: Any = None) -> None:
    df = params_table.value
    if df is None or len(df) == 0:
        return
    with engine().begin() as conn:
        for _, row in df.iterrows():
            conn.execute(
                text(
                    """
                    INSERT INTO strategy_params(scope, key, val)
                    VALUES (:scope, :key, :val)
                    ON CONFLICT (scope, key) DO UPDATE
                    SET val = :val,
                        updated_at = now()
                    """
                ),
                {"scope": row["scope"], "key": row["key"], "val": str(row["val"])},
            )
    pn.state.notifications.success("Parametros actualizados.")
    refresh_params_table()


save_params_button.on_click(save_params)
params_pane = pn.Column(params_table, save_params_button)


# ---------------------------------------------------------------------------
# Backtest tab (single run)
# ---------------------------------------------------------------------------
bt_table = pn.widgets.Tabulator(pagination="local", page_size=10, selectable=True)
bt_trades = pn.widgets.Tabulator(pagination="local", page_size=20)
run_bt_button = pn.widgets.Button(name="Correr backtest (1Min ultimos 10 dias)", button_type="primary")

bt_summary_table = pn.widgets.Tabulator(pagination="local", page_size=10, selectable=False, disabled=True)

_style_tables(bt_table, bt_trades, bt_summary_table)
bt_summary_table.formatters = {"summary_text": {"type": "textarea"}}


def refresh_backtests() -> None:
    bt_table.value = _query(
        "SELECT id, timeframe, start_ts, end_ts, summary, created_at FROM backtests ORDER BY id DESC LIMIT 25"
    )
    bt_summary_table.value = _query(
        "SELECT id, timeframe, start_ts, end_ts, summary_text, created_at "
        "FROM v_backtests_recent_text ORDER BY created_at DESC LIMIT 50"
    )


def _load_trades(event: Any) -> None:
    selection = None
    if event is not None and hasattr(event, 'new'):
        selection = event.new
    if not selection:
        selection = bt_table.selection
    if not selection:
        bt_trades.value = pd.DataFrame()
        return
    bt_id = selection[0]['id']
    bt_trades.value = _query(
        "SELECT * FROM backtest_trades WHERE backtest_id = :id ORDER BY ts_entry",
        {"id": bt_id},
    )


bt_table.param.watch(_load_trades, 'selection')


def run_backtest(_: Any = None) -> None:
    from src.backtest.run_bt import run as run_bt

    end = dt.datetime.utcnow()
    start = end - dt.timedelta(days=10)
    run_bt(timeframe="1Min", start=start.isoformat() + "Z", end=end.isoformat() + "Z", initial_cash=100000)
    refresh_backtests()


run_bt_button.on_click(run_backtest)

backtest_pane = pn.Column(
    pn.Row(run_bt_button),
    pn.pane.Markdown("### Summary JSON (formateado)"),
    bt_summary_table,
    pn.pane.Markdown("### Backtests recientes"),
    bt_table,
    pn.pane.Markdown("### Trades del backtest"),
    bt_trades,
    sizing_mode="stretch_width",
)


# ---------------------------------------------------------------------------
# Alertas tab
# ---------------------------------------------------------------------------
# Alertas tab
# ---------------------------------------------------------------------------
alerts_table = pn.widgets.Tabulator(pagination="local", page_size=20, selectable=True)
alerts_counter = pn.indicators.Number(name="No leidas", value=0, format="{value}")
alerts_mark_btn = pn.widgets.Button(name="Marcar como leidas", button_type="primary")
alerts_mark_all_btn = pn.widgets.Button(name="Marcar todas", button_type="warning")
alerts_refresh_btn = pn.widgets.Button(name="Refrescar alertas", button_type="default")
alerts_auto_toggle = pn.widgets.Toggle(name="Auto-refresco (10s)", value=True)

_style_tables(alerts_table)

_alerts_callback_ref: Dict[str, Any] = {"cb": None}
_last_seen_alert: List[int] = [0]


def _refresh_alerts() -> None:
    try:
        alerts_table.value = _query(
            "SELECT id, ts, symbol, category, severity, title, message, unread FROM v_alerts_recent"
        )
        counts = _query("SELECT unread_count, total_count FROM v_alert_counts")
        if isinstance(counts, pd.DataFrame) and not counts.empty:
            try:
                alerts_counter.value = float(counts.iloc[0]["unread_count"])
            except Exception:
                alerts_counter.value = 0
        else:
            alerts_counter.value = 0
    except Exception as exc:  # pragma: no cover
        log.exception("Error refrescando alertas: %s", exc)


def _mark_alerts(_: Any = None) -> None:
    selected = alerts_table.selection or []
    if not selected:
        pn.state.notifications.info("Selecciona alertas para marcar como leidas.")
        return
    ids: list[int] = []
    data = alerts_table.value
    for row in selected:
        if isinstance(row, dict):
            ids.append(int(row.get("id", 0)))
        elif isinstance(row, (tuple, list)):
            try:
                ids.append(int(row[0]))
            except Exception:
                continue
        elif isinstance(row, int):
            try:
                if isinstance(data, pd.DataFrame) and 0 <= row < len(data):
                    ids.append(int(data.iloc[row]["id"]))
            except Exception:
                continue
    ids = [id_ for id_ in ids if id_]
    if not ids:
        pn.state.notifications.warning("No pude resolver los IDs seleccionados.")
        return
    with engine().begin() as conn:
        conn.execute(text("UPDATE alerts SET unread = false WHERE id = ANY(:ids)"), {"ids": ids})
    pn.state.notifications.success(f"{len(ids)} alerta(s) marcada(s) como leidas.")
    _refresh_alerts()


def _mark_all_alerts(_: Any = None) -> None:
    data = alerts_table.value
    if not isinstance(data, pd.DataFrame) or data.empty:
        pn.state.notifications.info("No hay alertas para marcar.")
        return
    ids = [int(x) for x in data.get("id", []) if pd.notna(x)]
    if not ids:
        pn.state.notifications.warning("No se encontraron IDs válidos en la tabla.")
        return
    with engine().begin() as conn:
        conn.execute(text("UPDATE alerts SET unread = false WHERE id = ANY(:ids)"), {"ids": ids})
    pn.state.notifications.success(f"{len(ids)} alerta(s) marcadas como leidas.")
    _refresh_alerts()


def _toast_new_alerts() -> None:
    try:
        with engine().begin() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT id, severity, title, message
                    FROM alerts
                    WHERE unread = true AND id > :last
                    ORDER BY id DESC LIMIT 10
                    """
                ),
                {"last": _last_seen_alert[0]},
            ).mappings().all()
        if not rows:
            return
        _last_seen_alert[0] = max(_last_seen_alert[0], max(row["id"] for row in rows))
        for row in reversed(rows):
            msg = f"**{row['title']}** - {row['message']}"
            severity = row["severity"]
            if severity == "error":
                pn.state.notifications.error(msg, duration=6000)
            elif severity == "warn":
                pn.state.notifications.warning(msg, duration=5000)
            elif severity == "success":
                pn.state.notifications.success(msg, duration=4000)
            else:
                pn.state.notifications.info(msg, duration=3000)
    except Exception as exc:  # pragma: no cover
        log.exception("toast_new_alerts error: %s", exc)


def _toggle_alert_callback(_: Any = None) -> None:
    cb = _alerts_callback_ref.get("cb")
    if alerts_auto_toggle.value:
        if cb is None:
            _alerts_callback_ref["cb"] = pn.state.add_periodic_callback(
                lambda: (_refresh_alerts(), _toast_new_alerts()),
                period=10_000,
                start=True,
            )
    else:
        if cb is not None:
            cb.stop()
            _alerts_callback_ref["cb"] = None


alerts_mark_btn.on_click(_mark_alerts)
alerts_mark_all_btn.on_click(_mark_all_alerts)
alerts_refresh_btn.on_click(lambda _: _refresh_alerts())
alerts_auto_toggle.param.watch(_toggle_alert_callback, "value")

alerts_pane = pn.Column(
    pn.Row(alerts_mark_btn, alerts_mark_all_btn, alerts_refresh_btn, alerts_auto_toggle, alerts_counter),
    alerts_table,
    sizing_mode="stretch_width",
)


# ---------------------------------------------------------------------------
# Reportes tab (visualizations + comparisons + walk-forward)
# ---------------------------------------------------------------------------
bt_list = pn.widgets.Tabulator(pagination="local", page_size=15, selectable=True)
compare_button = pn.widgets.Button(name="Comparar seleccionados", button_type="primary")
export_button = pn.widgets.Button(name="Exportar trades CSV (1ro)", button_type="default")
equity_pane = pn.pane.PNG(sizing_mode="stretch_width")
pnl_hist_pane = pn.pane.PNG(sizing_mode="stretch_width")
compare_table = pn.widgets.Tabulator(pagination="local", page_size=12)

wf_timeframe = pn.widgets.Select(name="Timeframe", options=["1Min", "5Min", "15Min", "1Day"], value="1Min")
wf_k_folds = pn.widgets.IntSlider(name="K folds", start=2, end=8, value=4)
wf_button = pn.widgets.Button(name="Correr Walk-Forward", button_type="warning")
wf_table = pn.widgets.Tabulator(pagination="local", page_size=15)

_style_tables(bt_list, compare_table, wf_table)


def refresh_reports_table() -> None:
    bt_list.value = _query(
        "SELECT id, timeframe, start_ts, end_ts, created_at FROM backtests ORDER BY id DESC LIMIT 200"
    )
    wf_table.value = _query(
        "SELECT id, timeframe, k_folds, fold_idx, start_ts, end_ts, summary, created_at FROM backtests_wf ORDER BY id DESC LIMIT 200"
    )


def compare_runs(_: Any = None) -> None:
    if not bt_list.selection:
        pn.state.notifications.error("Selecciona al menos un backtest.")
        return
    ids = [row["id"] for row in bt_list.selection]
    from src.backtest.reports import compare_runs as _compare

    df = _compare(ids)
    if df.empty:
        pn.state.notifications.error("Sin datos para comparar.")
        return
    compare_table.value = df
    pn.state.notifications.success(f"Comparados {len(ids)} runs.")


def export_trades(_: Any = None) -> None:
    if not bt_list.selection:
        pn.state.notifications.error("Selecciona un backtest para exportar.")
        return
    bt_id = bt_list.selection[0]["id"]
    from src.backtest.reports import export_csv

    path = export_csv(bt_id)
    pn.state.notifications.success(f"Trades exportados a {path}")


def load_report_images(event: Any = None) -> None:
    selection = None
    if event is not None and hasattr(event, 'new'):
        selection = event.new
    if not selection:
        selection = bt_list.selection
    if not selection:
        equity_pane.object = None
        pnl_hist_pane.object = None
        return
    bt_id = selection[0]['id']
    from src.backtest.reports import save_equity_plot, save_pnl_hist

    equity_pane.object = save_equity_plot(bt_id)
    pnl_hist_pane.object = save_pnl_hist(bt_id)


def run_walkforward(_: Any = None) -> None:
    from src.backtest.walkforward import run as wf_run

    wf_run(timeframe=wf_timeframe.value, k_folds=wf_k_folds.value)
    wf_table.value = _query(
        "SELECT id, timeframe, k_folds, fold_idx, start_ts, end_ts, summary, created_at FROM backtests_wf ORDER BY id DESC LIMIT 200"
    )


compare_button.on_click(compare_runs)
export_button.on_click(export_trades)
bt_list.param.watch(load_report_images, 'selection')
wf_button.on_click(run_walkforward)

reports_backtests_pane = pn.Column(
    pn.pane.Markdown("### Backtests disponibles"),
    bt_list,
    pn.Row(compare_button, export_button),
    pn.pane.Markdown("### Graficos del run seleccionado"),
    pn.Row(equity_pane, pnl_hist_pane),
    pn.pane.Markdown("### Comparacion"),
    compare_table,
    pn.pane.Markdown("### Walk-forward"),
    pn.Row(wf_timeframe, wf_k_folds, wf_button),
    wf_table,
)

rep_table = pn.widgets.Tabulator(pagination="local", page_size=15)
btn_rep_daily = pn.widgets.Button(name="Generar Diario (EOD)", button_type="primary")
btn_rep_weekly = pn.widgets.Button(name="Generar Semanal", button_type="success")
btn_open_file = pn.widgets.Button(name="Abrir archivo externo", button_type="default")
rep_html_view = pn.pane.HTML(height=600, sizing_mode="stretch_width")

_style_tables(rep_table)


def _load_reports() -> pd.DataFrame:
    return _query(
        """
        SELECT id, created_at, period, title, path
        FROM reports
        ORDER BY created_at DESC
        LIMIT 100
        """
    )


def _refresh_reports() -> None:
    rep_table.value = _load_reports()


def _gen_daily(_: Any = None) -> None:
    from src.services.reports_narrator import generate as _generate_report

    result = _generate_report("daily")
    pn.state.notifications.success(f"Reporte generado: {result['title']}")
    _refresh_reports()


def _gen_weekly(_: Any = None) -> None:
    from src.services.reports_narrator import generate as _generate_report

    result = _generate_report("weekly")
    pn.state.notifications.success(f"Reporte generado: {result['title']}")
    _refresh_reports()


def _preview_report(event: Any = None) -> None:
    selection = None
    if event is not None and hasattr(event, "new"):
        selection = event.new
    if not selection:
        selection = rep_table.selection
    if not selection:
        rep_html_view.object = "<p class='muted'>Selecciona un reporte para previsualizar.</p>"
        return
    path = selection[0].get("path")
    if not path:
        rep_html_view.object = "<p class='muted'>Selecciona un reporte valido.</p>"
        return
    try:
        rep_html_view.object = Path(path).read_text(encoding="utf-8")
    except Exception as exc:  # pragma: no cover - dashboard
        rep_html_view.object = f"<p>Error leyendo reporte: {exc}</p>"


def _announce_path(_: Any = None) -> None:
    selections = rep_table.selection or []
    if selections:
        pn.state.notifications.info(f"Archivo: {selections[0]['path']}")


btn_rep_daily.on_click(_gen_daily)
btn_rep_weekly.on_click(_gen_weekly)
btn_open_file.on_click(_announce_path)
rep_table.param.watch(_preview_report, "selection")

narrador_tab = pn.Column(
    pn.Row(btn_rep_daily, btn_rep_weekly, btn_open_file),
    rep_table,
    pn.pane.Markdown("### Vista previa"),
    rep_html_view,
)

reports_pane = pn.Tabs(
    ("Analisis Backtests", reports_backtests_pane),
    ("Narrador", narrador_tab),
)



# ---------------------------------------------------------------------------
# Live Ops tab
# ---------------------------------------------------------------------------
mode_select = pn.widgets.Select(name="Modo estrategia", options=["OFF", "SIM", "PAPER"], value="OFF")
mode_note = pn.widgets.TextInput(name="Nota", placeholder="Descripcion del estado actual")
btn_set_mode = pn.widgets.Button(name="Aplicar modo", button_type="primary")

acct_indicator = pn.indicators.Number(name="Equity (broker)", value=0.0, format="$ {value:,.2f}")
cash_indicator = pn.indicators.Number(name="Cash (broker)", value=0.0, format="$ {value:,.2f}")
btn_sync = pn.widgets.Button(name="Sync broker -> DB", button_type="success")
btn_recon = pn.widgets.Button(name="Reconciliar", button_type="warning")

broker_table = pn.widgets.Tabulator(pagination="local", page_size=20)
db_exposure_table = pn.widgets.Tabulator(pagination="local", page_size=20)
recon_table = pn.widgets.Tabulator(pagination="local", page_size=20)
journal_table = pn.widgets.Tabulator(pagination="local", page_size=20)

_style_tables(broker_table, db_exposure_table, recon_table, journal_table)


def _load_strategy_state() -> None:
    try:
        df = _query("SELECT mode, note FROM strategy_state WHERE scope = 'global' LIMIT 1")
        if df.empty:
            mode_select.value = "OFF"
            mode_note.value = ""
            return
        mode_select.value = df.loc[0, "mode"] or "OFF"
        mode_note.value = df.loc[0, "note"] or ""
    except Exception as exc:  # pragma: no cover - dashboard
        log.exception("No se pudo cargar strategy_state: %s", exc)


def _apply_mode(_: Any = None) -> None:
    try:
        new_mode = set_mode(mode_select.value, (mode_note.value or "").strip() or None)
        pn.state.notifications.success(f"Modo actualizado: {new_mode}")
    except Exception as exc:  # pragma: no cover - dashboard
        log.exception("No se pudo actualizar modo: %s", exc)
        pn.state.notifications.error("Error actualizando modo de estrategia.")
    finally:
        _load_strategy_state()


def _refresh_live_ops() -> None:
    try:
        acct_df = _query(
            """
            SELECT equity, cash
            FROM broker_account
            WHERE id = 'paper'
            ORDER BY last_updated DESC
            LIMIT 1
            """
        )
        if not acct_df.empty:
            acct_indicator.value = float(acct_df.loc[0, "equity"] or 0.0)
            cash_indicator.value = float(acct_df.loc[0, "cash"] or 0.0)
        else:
            acct_indicator.value = 0.0
            cash_indicator.value = 0.0

        broker_table.value = _query(
            "SELECT symbol, qty, avg_price, updated_at FROM broker_positions ORDER BY symbol"
        )
        db_exposure_table.value = _query(
            "SELECT symbol, qty, notional FROM v_exposure_by_symbol ORDER BY notional DESC NULLS LAST"
        )
        recon_table.value = _query(
            """
            SELECT ts, symbol, db_qty, broker_qty, status, message
            FROM reconciliation_log
            ORDER BY ts DESC
            LIMIT 200
            """
        )
        journal_table.value = _query(
            """
            SELECT ts, category, title, message
            FROM journal
            ORDER BY ts DESC
            LIMIT 200
            """
        )
    except Exception as exc:  # pragma: no cover - dashboard
        log.exception("Error refrescando Live Ops: %s", exc)


def _sync_now(_: Any = None) -> None:
    try:
        from src.services.position_sync import run as sync_run

        sync_run()
        _refresh_live_ops()
        pn.state.notifications.success("Sync completado.")
    except Exception as exc:  # pragma: no cover - dashboard
        log.exception("Error en sync broker: %s", exc)
        pn.state.notifications.error("Error al sincronizar broker.")


def _recon_now(_: Any = None) -> None:
    try:
        from src.services.reconcile import run as recon_run

        recon_run()
        _refresh_live_ops()
        pn.state.notifications.success("Reconciliacion ejecutada.")
    except Exception as exc:  # pragma: no cover - dashboard
        log.exception("Error en reconciliacion: %s", exc)
        pn.state.notifications.error("Error al ejecutar reconciliacion.")


btn_set_mode.on_click(_apply_mode)
btn_sync.on_click(_sync_now)
btn_recon.on_click(_recon_now)

live_ops_pane = pn.Column(
    pn.Row(mode_select, mode_note, btn_set_mode),
    pn.Row(acct_indicator, cash_indicator, btn_sync, btn_recon),
    pn.pane.Markdown("### Posiciones (broker)"),
    broker_table,
    pn.pane.Markdown("### Exposicion (DB)"),
    db_exposure_table,
    pn.pane.Markdown("### Reconciliacion"),
    recon_table,
    pn.pane.Markdown("### Journal"),
    journal_table,
)

_load_strategy_state()
_refresh_live_ops()

# ---------------------------------------------------------------------------
# Universo / Screener tab
# ---------------------------------------------------------------------------
txt_symbol = pn.widgets.TextInput(name="Simbolo", placeholder="AAPL")
btn_add_symbol = pn.widgets.Button(name="Agregar", button_type="success")
btn_disable_symbol = pn.widgets.Button(name="Deshabilitar", button_type="warning")
btn_enable_symbol = pn.widgets.Button(name="Habilitar", button_type="primary")
chk_allow_premarket = pn.widgets.Checkbox(name="Premarket", value=False)
chk_allow_postmarket = pn.widgets.Checkbox(name="Postmarket", value=False)
btn_save_session = pn.widgets.Button(name="Guardar prefs", button_type="primary")

universe_table = pn.widgets.Tabulator(pagination="local", page_size=25, selectable=True)
screener_table = pn.widgets.Tabulator(pagination="local", page_size=25)

_style_tables(universe_table, screener_table)

btn_run_screener = pn.widgets.Button(name="Run Screener (1Min)", button_type="primary")

flt_min_mp = pn.widgets.FloatSlider(name="MIN_MP", start=0, end=100, step=1, value=68)
flt_min_int = pn.widgets.FloatSlider(name="MIN_INT", start=0, end=100, step=1, value=20)
flt_min_rvol = pn.widgets.FloatSlider(name="MIN_RVOL", start=0.5, end=5.0, step=0.1, value=1.1)
flt_rsi_min = pn.widgets.IntSlider(name="RSI_MIN", start=0, end=100, step=1, value=45)
flt_rsi_max = pn.widgets.IntSlider(name="RSI_MAX", start=0, end=100, step=1, value=75)
flt_price_min = pn.widgets.FloatInput(name="PRICE_MIN", value=2.0)
flt_price_max = pn.widgets.FloatInput(name="PRICE_MAX", value=2500.0)


def _load_universe() -> pd.DataFrame:
    try:
        return _query(
            """
            SELECT u.symbol,
                   u.enabled,
                   COALESCE(p.allow_premarket, false) AS premarket,
                   COALESCE(p.allow_postmarket, false) AS postmarket,
                   u.added_at
            FROM universe u
            LEFT JOIN symbol_session_prefs p ON p.symbol = u.symbol
            ORDER BY u.symbol
            """
        )
    except Exception as exc:  # pragma: no cover - dashboard
        log.exception("Error cargando universo: %s", exc)
        return pd.DataFrame()


def _refresh_universe() -> None:
    universe_table.value = _load_universe()


def _selected_symbols() -> List[str]:
    data = universe_table.value
    selected = universe_table.selection or []
    symbols: List[str] = []
    if isinstance(data, pd.DataFrame):
        for idx in selected:
            try:
                sym = data.iloc[idx]["symbol"]
                if isinstance(sym, str):
                    symbols.append(sym.upper())
            except Exception:
                continue
    elif isinstance(data, list):
        for row_idx in selected:
            try:
                sym = data[row_idx].get("symbol")
                if isinstance(sym, str):
                    symbols.append(sym.upper())
            except Exception:
                continue
    return symbols


def _add_symbol(_=None) -> None:
    symbol = txt_symbol.value.strip().upper()
    if not symbol:
        pn.state.notifications.info("Escribe un simbolo.")
        return
    from sqlalchemy import text as _text

    with engine().begin() as conn:
        conn.execute(
            _text(
                "INSERT INTO universe(symbol, enabled) VALUES(:symbol, true) ON CONFLICT(symbol) DO NOTHING"
            ),
            {"symbol": symbol},
        )
    txt_symbol.value = ""
    _refresh_universe()
    pn.state.notifications.success(f"{symbol} agregado.")


def _set_enabled(enabled: bool) -> None:
    symbols = _selected_symbols()
    if not symbols:
        pn.state.notifications.info("Selecciona al menos un simbolo.")
        return
    from sqlalchemy import text as _text

    with engine().begin() as conn:
        for symbol in symbols:
            conn.execute(
                _text("UPDATE universe SET enabled = :enabled WHERE symbol = :symbol"),
                {"enabled": enabled, "symbol": symbol},
            )
    _refresh_universe()
    pn.state.notifications.success(
        ("Habilitados" if enabled else "Deshabilitados") + f": {', '.join(symbols)}"
    )


def _save_session_prefs(_=None) -> None:
    symbols = _selected_symbols()
    if not symbols:
        pn.state.notifications.info("Selecciona al menos un simbolo.")
        return
    from sqlalchemy import text as _text

    with engine().begin() as conn:
        for symbol in symbols:
            conn.execute(
                _text(
                    """
                    INSERT INTO symbol_session_prefs(symbol, allow_premarket, allow_postmarket, updated_at)
                    VALUES(:symbol, :pre, :post, now())
                    ON CONFLICT(symbol) DO UPDATE
                    SET allow_premarket = :pre,
                        allow_postmarket = :post,
                        updated_at = now()
                    """
                ),
                {
                    "symbol": symbol,
                    "pre": chk_allow_premarket.value,
                    "post": chk_allow_postmarket.value,
                },
            )
    _refresh_universe()
    pn.state.notifications.success("Preferencias guardadas.")


def _run_screener(_=None) -> None:
    try:
        from src.screener.screener import run as run_screener

        filters = {
            "MIN_MP": flt_min_mp.value,
            "MIN_INT": flt_min_int.value,
            "MIN_RVOL": flt_min_rvol.value,
            "RSI_BAND": [flt_rsi_min.value, flt_rsi_max.value],
            "PRICE_MIN": flt_price_min.value,
            "PRICE_MAX": flt_price_max.value,
        }
        screener_table.value = run_screener(filters, "1Min")
    except Exception as exc:  # pragma: no cover - dashboard
        log.exception("Error ejecutando screener: %s", exc)
        pn.state.notifications.error("Error al ejecutar screener.")


btn_add_symbol.on_click(_add_symbol)
btn_disable_symbol.on_click(lambda *_: _set_enabled(False))
btn_enable_symbol.on_click(lambda *_: _set_enabled(True))
btn_save_session.on_click(_save_session_prefs)
btn_run_screener.on_click(_run_screener)

universe_pane = pn.Column(
    pn.pane.Markdown("### Universo"),
    pn.Row(txt_symbol, btn_add_symbol, btn_disable_symbol, btn_enable_symbol),
    pn.Row(chk_allow_premarket, chk_allow_postmarket, btn_save_session),
    universe_table,
    pn.pane.Markdown("### Screener"),
    pn.Row(flt_min_mp, flt_min_int, flt_min_rvol),
    pn.Row(flt_rsi_min, flt_rsi_max, flt_price_min, flt_price_max),
    btn_run_screener,
    screener_table,
)

_refresh_universe()
_load_risk_limits_tables()

# --- Aprendizaje (River) ---
learn_scope = pn.widgets.Select(name="Scope", options=["global:1Min", "global:5Min", "global:15Min"], value="global:1Min")
alpha_ewma = pn.widgets.FloatSlider(name="EWMA alpha (offsets)", start=0.05, end=0.8, step=0.05, value=0.2)
lb_days = pn.widgets.IntSlider(name="Lookback etiquetas (dias)", start=2, end=30, step=1, value=7)
btn_train = pn.widgets.Button(name="Entrenar ahora", button_type="primary")
btn_apply = pn.widgets.Button(name="Aplicar politica manual", button_type="default")
btn_export = pn.widgets.Button(name="Exportar modelo (b64)", button_type="default")
btn_import = pn.widgets.Button(name="Importar modelo (b64)", button_type="warning")
txt_b64 = pn.widgets.TextAreaInput(name="Modelo b64", height=150)
tbl_metrics = pn.widgets.Tabulator(pagination="local", page_size=20)
tbl_events = pn.widgets.Tabulator(pagination="local", page_size=20)

_style_tables(tbl_metrics, tbl_events)


def _refresh_learning():
    tbl_metrics.value = _query(
        """
        SELECT ts, scope, auc, brier, logloss, n_samples
        FROM learning_metrics
        ORDER BY ts DESC
        LIMIT 100
        """
    )
    tbl_events.value = _query(
        """
        SELECT ts, symbol, timeframe, y_true, y_pred_prob
        FROM learning_events
        ORDER BY ts DESC
        LIMIT 100
        """
    )


def _train_now(_: Any = None):
    from src.learning.trainer import run as _run_learning

    scope = learn_scope.value
    tf = scope.split(":")[1]
    result = _run_learning(
        timeframe=tf,
        scope=scope,
        ewma_alpha=alpha_ewma.value,
        label_lookback_days=lb_days.value,
    )
    pn.state.notifications.success(
        f"Entrenamiento completado ({result['n_updates']} muestras). Offset: {result.get('updates', {})}"
    )
    _refresh_learning()


def _apply_policy(_: Any = None):
    from src.learning.trainer import _smooth_update

    _smooth_update({"BUY_T_OFF": 0.0, "ADD_T_OFF": 0.0, "SELL_T_OFF": 0.0}, alpha_ewma.value)
    pn.state.notifications.info("Politica aplicada (offsets 0, demo).")


def _export_model(_: Any = None):
    from src.learning.serde import to_b64

    with engine().begin() as conn:
        row = conn.execute(
            text("SELECT blob FROM learning_models WHERE scope = :scope"),
            {"scope": learn_scope.value},
        ).fetchone()
    if not row or not row[0]:
        pn.state.notifications.warning("No hay modelo para exportar.")
        return
    txt_b64.value = to_b64(bytes(row[0]))
    pn.state.notifications.success("Modelo exportado a base64.")


def _import_model(_: Any = None):
    from src.learning.serde import from_b64

    data = txt_b64.value.strip()
    if not data:
        pn.state.notifications.warning("Pega un modelo en formato base64.")
        return
    blob = from_b64(data)
    with engine().begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO learning_models(scope, algo, blob, updated_at)
                VALUES (:scope, 'StdScaler|LogReg(Adam)', :blob, now())
                ON CONFLICT(scope) DO UPDATE
                  SET blob = :blob,
                      updated_at = now()
                """
            ),
            {"scope": learn_scope.value, "blob": blob},
        )
    pn.state.notifications.success("Modelo importado.")


btn_train.on_click(_train_now)
btn_apply.on_click(_apply_policy)
btn_export.on_click(_export_model)
btn_import.on_click(_import_model)

learn_pane = pn.Column(
    pn.Row(learn_scope, alpha_ewma, lb_days, btn_train, btn_apply),
    pn.Row(btn_export, btn_import),
    txt_b64,
    pn.pane.Markdown("### Metricas"),
    tbl_metrics,
    pn.pane.Markdown("### Eventos recientes"),
    tbl_events,
)
_refresh_learning()
_refresh_reports()

# ---------------------------------------------------------------------------
# Experimentos tab
# ---------------------------------------------------------------------------
exp_var_name = pn.widgets.TextInput(name="Nombre variante", placeholder="LOW_THRESH")
exp_var_params = pn.widgets.TextAreaInput(
    name="Params (JSON)", height=120, placeholder='{"BUY_T":66,"SELL_T":48}'
)
exp_btn_add = pn.widgets.Button(name="Agregar/Actualizar variante", button_type="success")
exp_btn_toggle = pn.widgets.Button(name="Toggle habilitar", button_type="warning")
exp_tbl_vars = pn.widgets.Tabulator(pagination="local", page_size=10)

exp_epsilon = pn.widgets.FloatSlider(
    name="epsilon (explore)", start=0.0, end=0.5, step=0.05, value=0.1
)
exp_btn_alloc = pn.widgets.Button(name="Reasignar bandit", button_type="primary")
exp_tbl_alloc = pn.widgets.Tabulator(pagination="local", page_size=20)

exp_btn_shadow = pn.widgets.Button(name="Correr Shadow ahora", button_type="primary")
exp_tbl_shadow = pn.widgets.Tabulator(pagination="local", page_size=15)

exp_tbl_tca = pn.widgets.Tabulator(pagination="local", page_size=15)

exp_tbl_dh = pn.widgets.Tabulator(pagination="local", page_size=15)
exp_btn_dh = pn.widgets.Button(name="Chequear DataHealth", button_type="default")

_style_tables(exp_tbl_vars, exp_tbl_alloc, exp_tbl_shadow, exp_tbl_tca, exp_tbl_dh)


def _exp_query(sql: str) -> pd.DataFrame:
    try:
        return _query(sql)
    except Exception as exc:  # pragma: no cover - solo UI
        log.exception("Error cargando data Experimentos: %s", exc)
        return pd.DataFrame()


def _exp_refresh() -> None:
    exp_tbl_vars.value = _exp_query(
        "SELECT id, name, enabled, params, created_at FROM exp_variants ORDER BY id"
    )
    exp_tbl_alloc.value = _exp_query(
        "SELECT symbol, variant, weight, updated_at FROM exp_bandit_alloc ORDER BY symbol, weight DESC"
    )
    exp_tbl_shadow.value = _exp_query(
        "SELECT ts_entry, symbol, variant, tf, qty, pnl, reason FROM shadow_trades ORDER BY id DESC LIMIT 200"
    )
    exp_tbl_tca.value = _exp_query(
        "SELECT ts_submit, symbol, side, qty, spread_bps, slippage_bps, time_to_fill_sec FROM tca_metrics ORDER BY id DESC LIMIT 200"
    )
    exp_tbl_dh.value = _exp_query(
        "SELECT ts, timeframe, symbols_ok, symbols_total, gaps, spikes, wide_spreads, notes FROM data_health ORDER BY id DESC LIMIT 50"
    )


def _exp_add_variant(_: Any = None) -> None:
    import json as _json

    name = exp_var_name.value.strip()
    if not name:
        pn.state.notifications.warning("Nombre requerido.")
        return
    try:
        params = _json.loads(exp_var_params.value or "{}")
    except Exception as exc:
        pn.state.notifications.error(f"JSON inválido: {exc}")
        return

    with engine().begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO exp_variants(name, params, enabled)
                VALUES (:name, CAST(:params AS JSONB), true)
                ON CONFLICT(name)
                DO UPDATE SET params = CAST(:params AS JSONB), enabled = true
                """
            ),
            {"name": name, "params": _json.dumps(params)},
        )
    pn.state.notifications.success("Variante guardada/activada.")
    _exp_refresh()


def _exp_toggle_variant(_: Any = None) -> None:
    selection = exp_tbl_vars.selection or []
    if not selection:
        pn.state.notifications.info("Selecciona una variante.")
        return
    df = exp_tbl_vars.value
    if df is None or df.empty:
        return
    sel = selection[0]
    if isinstance(sel, dict):
        row_id = sel.get("id")
    else:
        row_id = df.iloc[sel]["id"]
    with engine().begin() as conn:
        conn.execute(text("UPDATE exp_variants SET enabled = NOT enabled WHERE id = :id"), {"id": row_id})
    _exp_refresh()


def _exp_alloc_now(_: Any = None) -> None:
    from src.experiments.bandit import allocate

    allocate(exp_epsilon.value)
    _exp_refresh()


def _exp_run_shadow(_: Any = None) -> None:
    from src.experiments.shadow_engine import run as _shadow_run

    _shadow_run("1Min")
    _exp_refresh()


def _exp_dh_now(_: Any = None) -> None:
    from src.services.data_health import run as _dh_run

    _dh_run()
    _exp_refresh()


exp_btn_add.on_click(_exp_add_variant)
exp_btn_toggle.on_click(_exp_toggle_variant)
exp_btn_alloc.on_click(_exp_alloc_now)
exp_btn_shadow.on_click(_exp_run_shadow)
exp_btn_dh.on_click(_exp_dh_now)

experiments_pane = pn.Column(
    pn.pane.Markdown("### Variantes (A/B/…)"),
    pn.Row(exp_var_name, exp_btn_add, exp_btn_toggle),
    exp_var_params,
    exp_tbl_vars,
    pn.pane.Markdown("### Bandit (epsilon-greedy)"),
    pn.Row(exp_epsilon, exp_btn_alloc),
    exp_tbl_alloc,
    pn.pane.Markdown("### Shadow (simulado)"),
    exp_btn_shadow,
    exp_tbl_shadow,
    pn.pane.Markdown("### TCA (órdenes PAPER)"),
    exp_tbl_tca,
    pn.pane.Markdown("### Data-Health"),
    exp_btn_dh,
    exp_tbl_dh,
)

# --- Fase 11: acciones automaticas ---
btn_gate = pn.widgets.Button(name="Auto-Gate ahora", button_type="danger")
btn_report = pn.widgets.Button(name="Reporte Experimentos (HTML)", button_type="primary")


def _gate_now(_event=None):
    from src.experiments.gating_orchestrator import run as _run_gate

    result = _run_gate()
    pn.state.notifications.success(f"Gating: {result.get('status', '?')}")


def _exp_report(_event=None):
    from src.experiments.experiments_report import generate as _generate_report

    result = _generate_report()
    pn.state.notifications.success(f"Reporte generado: {result['path']}")


btn_gate.on_click(_gate_now)
btn_report.on_click(_exp_report)

experiments_pane.append(pn.Row(btn_gate, btn_report))

_exp_refresh()

# === Pestaña: Canary & QA ===
can_name = pn.widgets.TextInput(name="Bundle (name)", placeholder="LOW_THRESH_v3")
can_params = pn.widgets.TextAreaInput(
    name="Params JSON", height=120, placeholder='{"BUY_T":66,"SELL_T":46}'
)
btn_save = pn.widgets.Button(name="Guardar bundle", button_type="success")
btn_deploy = pn.widgets.Button(name="Deploy / Promote Canary", button_type="primary")
btn_rb = pn.widgets.Button(name="Rollback Canary", button_type="danger")
tbl_roll = pn.widgets.Tabulator(pagination="local", page_size=12)
tbl_sel = pn.widgets.Tabulator(pagination="local", page_size=12)

btn_reg = pn.widgets.Button(name="Correr Regression Suite", button_type="warning")
tbl_reg = pn.widgets.Tabulator(pagination="local", page_size=15)

rep_sym = pn.widgets.TextInput(name="Replay Symbol", value="AAPL")
rep_tf = pn.widgets.Select(
    name="Timeframe", options=["1Min", "5Min", "15Min"], value="1Min"
)
rep_start = pn.widgets.DatetimeInput(name="Inicio", value=None)
rep_end = pn.widgets.DatetimeInput(name="Fin", value=None)
btn_replay = pn.widgets.Button(name="Encolar Replay", button_type="primary")
tbl_replay = pn.widgets.Tabulator(pagination="local", page_size=15)

_style_tables(tbl_roll, tbl_sel, tbl_reg, tbl_replay)


def _refresh_canary() -> None:
    tbl_roll.value = _query(
        "SELECT id, name, stage, percent, status, started_at, ended_at "
        "FROM canary_rollouts ORDER BY id DESC LIMIT 50"
    )
    tbl_sel.value = _query(
        "SELECT symbol, name FROM canary_selector ORDER BY symbol LIMIT 200"
    )
    tbl_reg.value = _query(
        "SELECT ts, slug, passed, details FROM regression_runs "
        "ORDER BY id DESC LIMIT 50"
    )
    tbl_replay.value = _query(
        "SELECT id, symbol, timeframe, start_date, end_date, status, result, finished_at "
        "FROM replay_jobs ORDER BY id DESC LIMIT 50"
    )


def _save_bundle(_event=None):
    import json as _json

    name = can_name.value.strip()
    if not name:
        pn.state.notifications.error("Bundle requiere nombre.")
        return
    try:
        params = _json.loads(can_params.value or "{}")
    except Exception as exc:
        pn.state.notifications.error(f"JSON inválido: {exc}")
        return

    from sqlalchemy import text as _text

    with engine().begin() as conn:
        conn.execute(
            _text(
                """
                INSERT INTO canary_params(name, params)
                VALUES(:name, CAST(:params AS JSONB))
                ON CONFLICT(name) DO UPDATE SET params = CAST(:params AS JSONB)
                """
            ),
            {"name": name, "params": _json.dumps(params)},
        )
    pn.state.notifications.success("Bundle guardado.")
    _refresh_canary()


def _deploy_canary(_event=None):
    from src.canary.orchestrator import deploy as _deploy

    name = can_name.value.strip()
    if not name:
        pn.state.notifications.error("Especifica bundle.")
        return
    result = _deploy(name)
    pn.state.notifications.success(str(result))
    _refresh_canary()


def _rollback_canary(_event=None):
    from src.canary.orchestrator import rollback as _rollback

    name = can_name.value.strip()
    if not name:
        pn.state.notifications.error("Especifica bundle.")
        return
    _rollback(name, 0, "manual")
    pn.state.notifications.warning("Rollback ejecutado.")
    _refresh_canary()


def _run_regression(_event=None):
    from src.qa.regression_runner import run_all

    run_all()
    pn.state.notifications.info("Regression suite ejecutada.")
    _refresh_canary()


def _enqueue_replay(_event=None):
    from sqlalchemy import text as _text

    if not rep_start.value or not rep_end.value:
        pn.state.notifications.error("Indica fechas de inicio y fin.")
        return
    with engine().begin() as conn:
        conn.execute(
            _text(
                """
                INSERT INTO replay_jobs(symbol, timeframe, start_date, end_date, status)
                VALUES(:symbol, :timeframe, :start::date, :end::date, 'queued')
                """
            ),
            {
                "symbol": rep_sym.value.strip(),
                "timeframe": rep_tf.value,
                "start": rep_start.value,
                "end": rep_end.value,
            },
        )
    pn.state.notifications.success("Replay encolado.")
    _refresh_canary()


btn_save.on_click(_save_bundle)
btn_deploy.on_click(_deploy_canary)
btn_rb.on_click(_rollback_canary)
btn_reg.on_click(_run_regression)
btn_replay.on_click(_enqueue_replay)

canary_pane = pn.Column(
    pn.pane.Markdown("### Canary (params)"),
    pn.Row(can_name, btn_save, btn_deploy, btn_rb),
    can_params,
    pn.pane.Markdown("### Estado Canary"),
    tbl_roll,
    pn.pane.Markdown("### Asignación por símbolo (selector)"),
    tbl_sel,
    pn.pane.Markdown("### Regression"),
    btn_reg,
    tbl_reg,
    pn.pane.Markdown("### Historical Replay"),
    pn.Row(rep_sym, rep_tf, rep_start, rep_end, btn_replay),
    tbl_replay,
)

# === Pestaña: Tuner (Bayes + Walk-Forward) ===
tn_folds = pn.widgets.IntSlider(
    name="Folds",
    start=2,
    end=6,
    step=1,
    value=int(os.getenv("TUNER_FOLDS", "3")),
)
tn_train = pn.widgets.IntSlider(
    name="Train (días)",
    start=10,
    end=60,
    step=1,
    value=int(os.getenv("TUNER_TRAIN_D", "20")),
)
tn_test = pn.widgets.IntSlider(
    name="Test (días)",
    start=3,
    end=15,
    step=1,
    value=int(os.getenv("TUNER_TEST_D", "5")),
)
tn_evals = pn.widgets.IntSlider(
    name="Max Evals",
    start=20,
    end=120,
    step=5,
    value=int(os.getenv("TUNER_EVALS", "40")),
)
btn_tune = pn.widgets.Button(name="Correr Tuner Ahora", button_type="primary")
tbl_wf = pn.widgets.Tabulator(pagination="local", page_size=20)
tbl_trials = pn.widgets.Tabulator(pagination="local", page_size=20)
tbl_base = pn.widgets.Tabulator(pagination="local", page_size=5)

_style_tables(tbl_wf, tbl_trials, tbl_base)


def _run_tuner_now(_event=None):
    from src.tuner.bayes_tuner import run as _run_tuner

    result = _run_tuner(
        n_folds=tn_folds.value,
        train_days=tn_train.value,
        test_days=tn_test.value,
        max_evals=tn_evals.value,
    )
    pn.state.notifications.success(
        f"Tuner run {result['run_id']} promoted={result['promoted']}"
    )
    _refresh_tuner()


def _refresh_tuner():
    tbl_wf.value = _query(
        "SELECT run_id, asof, n_folds, train_days, test_days, result "
        "FROM tuner_wf_runs ORDER BY id DESC LIMIT 20"
    )
    tbl_trials.value = _query(
        "SELECT run_id, fold, phase, params, metrics, created_at "
        "FROM tuner_trials ORDER BY id DESC LIMIT 50"
    )
    tbl_base.value = _query(
        "SELECT name, params, metrics, updated_at FROM tuner_baseline"
    )


btn_tune.on_click(_run_tuner_now)

tuner_pane = pn.Column(
    pn.pane.Markdown("### Tuner Bayesiano (Walk-Forward)"),
    pn.Row(tn_folds, tn_train, tn_test, tn_evals, btn_tune),
    pn.pane.Markdown("**Runs Walk-Forward**"),
    tbl_wf,
    pn.pane.Markdown("**Trials recientes**"),
    tbl_trials,
    pn.pane.Markdown("**Baseline actual**"),
    tbl_base,
)

# === Pestaña: Ops ===
ops_alerts_tbl = pn.widgets.Tabulator(pagination="local", page_size=15)
btn_ack_alerts = pn.widgets.Button(
    name="Marcar seleccionadas como atendidas", button_type="success"
)
btn_health = pn.widgets.Button(name="Run Healthchecks", button_type="primary")
btn_alerts = pn.widgets.Button(name="Evaluar Reglas de Alertas", button_type="warning")
btn_backup = pn.widgets.Button(name="Generar Backup", button_type="primary")
btn_ret = pn.widgets.Button(name="Limpiar Retención", button_type="default")
ops_logs = pn.widgets.TextAreaInput(
    name="Logs recientes (solo lectura)", disabled=True, height=180
)

_style_tables(ops_alerts_tbl)


def _load_alerts():
    try:
        return _query(
            "SELECT id, ts, kind, severity, title, body, ack "
            "FROM app_alerts ORDER BY id DESC LIMIT 200"
        )
    except Exception:
        return pd.DataFrame()


def _refresh_ops(_event=None):
    ops_alerts_tbl.value = _load_alerts()
    log_path = os.getenv("APP_LOG_PATH", "")
    if log_path:
        try:
            content = Path(log_path).expanduser()
            if content.exists():
                ops_logs.value = content.read_text(encoding="utf-8")[-4000:]
        except Exception:
            pass


def _ack_alerts(_event=None):
    selection = ops_alerts_tbl.selection or []
    if not selection:
        pn.state.notifications.info("Selecciona alertas.")
        return
    ids = tuple(row["id"] for row in selection)
    if not ids:
        return
    from sqlalchemy import text as _text

    with engine().begin() as conn:
        conn.execute(
            _text("UPDATE app_alerts SET ack=true WHERE id = ANY(:ids)"),
            {"ids": list(ids)},
        )
    pn.state.notifications.success("Alertas marcadas.")
    _refresh_ops()


def _run_health_click(_event=None):
    from src.ops.health import run_all

    ok = run_all()
    pn.state.notifications.success("Health OK" if ok else "Health con problemas")
    _refresh_ops()


def _run_alert_rules_click(_event=None):
    from src.ops.alerts import ruleset

    ruleset()
    pn.state.notifications.info("Reglas evaluadas.")
    _refresh_ops()


def _run_backup_click(_event=None):
    from src.ops.backup import pg_dump_snapshot

    path = pg_dump_snapshot()
    if path:
        pn.state.notifications.success(f"Backup generado: {path}")
    _refresh_ops()


def _run_retention_click(_event=None):
    from src.ops.backup import retention_cleanup

    removed = retention_cleanup()
    pn.state.notifications.success(f"Eliminados {removed} archivos antiguos.")
    _refresh_ops()


btn_ack_alerts.on_click(_ack_alerts)
btn_health.on_click(_run_health_click)
btn_alerts.on_click(_run_alert_rules_click)
btn_backup.on_click(_run_backup_click)
btn_ret.on_click(_run_retention_click)

ops_pane = pn.Column(
    pn.pane.Markdown("### Health & Alertas"),
    pn.Row(btn_health, btn_alerts),
    ops_alerts_tbl,
    btn_ack_alerts,
    pn.pane.Markdown("### Backups"),
    pn.Row(btn_backup, btn_ret),
    pn.pane.Markdown("### Logs"),
    ops_logs,
)

# ---------------------------------------------------------------------------
# Layout assembly
# ---------------------------------------------------------------------------
btn_refresh = pn.widgets.Button(name="Actualizar todo", button_type="primary")

tab_items = [
    ("Cuenta", account_table),
    ("Quotes", quotes_table),
    ("Posiciones", positions_table),
    ("Ordenes", orders_table),
    ("Candles", candles_table),
    ("Senales", signals_panel),
    ("Modelo", model_panel),
    ("Ordenes planificadas", exec_table),
    ("Alertas", alerts_pane),
    ("Riesgo", pn.Column(risk_tabs, pn.layout.Divider(), risk_limits_panel)),
    ("Estrategia/Params", params_pane),
    ("Backtest", backtest_pane),
    ("Universo/Screener", universe_pane),
    ("Live Ops", live_ops_pane),
    ("Narrador/Reportes", reports_pane),
    ("Experimentos", experiments_pane),
    ("Canary & QA", canary_pane),
    ("Ops", ops_pane),
    ("Tuner", tuner_pane),
    ("Aprendizaje", learn_pane),
]

legend_global = pn.Spacer(height=0)
header_account_label = pn.pane.Markdown("**Cuenta:** `(loading...)`")
header_equity_label = pn.pane.Markdown("**Equidad:** **(loading...)**", css_classes=["tos-strong"])
header = pn.Row(
    pn.pane.Markdown("## Bot Money Maker"),
    pn.Spacer(),
    pn.Row(header_account_label, pn.Spacer(width=8), header_equity_label),
    sizing_mode="stretch_width",
)

try:
    import pandas as _pd  # pylint: disable=import-outside-toplevel
    from src.ui.theme import section  # pylint: disable=import-outside-toplevel
    from src.ui.widgets import (  # pylint: disable=import-outside-toplevel
        badge,
        heat_tabulator,
        legend_compact,
        mini_kpi_card,
    )

    header_account_label = pn.pane.Markdown(
        f"**Cuenta:** `{os.getenv('ALPACA_ENV', 'PAPER')}`"
    )
    header_equity_label = pn.pane.Markdown("**Equidad:** **(loading...)**", css_classes=["tos-strong"])
    header = pn.Row(
        pn.Row(
            pn.pane.Markdown("## Bot Money Maker"),
            pn.Spacer(width=12),
            badge("live", "ok"),
        ),
        pn.Spacer(),
        pn.Row(header_account_label, pn.Spacer(width=8), header_equity_label),
        css_classes=["tos-card"],
        sizing_mode="stretch_width",
    )

    legend_global = pn.Row(
        legend_compact(
            [
                ("GO condiciones alineadas", "go"),
                ("HOLD monitorear", "hold"),
                ("NO evitar entrada", "no"),
            ]
        ),
        sizing_mode="stretch_width",
        css_classes=["tos-legend-bar"],
    )

    def _match(label: str, target: str) -> bool:
        return label.strip().lower() == target

    for idx, (label, pane) in enumerate(tab_items):
        name_lower = label.lower()
        if "experimentos" in name_lower:
            try:
                from src.experiments.metrics import (  # pylint: disable=import-outside-toplevel
                    exp_outcomes_recent,
                    latest_data_health,
                    tca_recent_summary,
                )

                dh = latest_data_health() or {}
                tca = tca_recent_summary(60) or {}
                rows = exp_outcomes_recent(180)
                dh_ratio = (
                    100.0 * (dh.get("symbols_ok", 0) / max(1, dh.get("symbols_total", 1)))
                    if dh
                    else 0.0
                )
                kpi_cards = pn.Row(
                    mini_kpi_card(
                        "Data-Health OK",
                        f"{dh_ratio:.0f}",
                        "%",
                        "Símbolos con vela reciente (1m)",
                    ),
                    mini_kpi_card(
                        "Slippage P50",
                        f"{(tca.get('slippage_med') or 0):.1f}",
                        "bps",
                        "Ejecución (60m)",
                    ),
                    mini_kpi_card(
                        "Spread P50",
                        f"{(tca.get('spread_med') or 0):.1f}",
                        "bps",
                        "Libro",
                    ),
                    mini_kpi_card(
                        "TTF P50",
                        f"{(tca.get('ttf_med') or 0):.1f}",
                        "s",
                        "Tiempo de llenado",
                    ),
                    css_classes=["tos-grid-gap"],
                )
                dfv = rows.copy() if isinstance(rows, _pd.DataFrame) else _pd.DataFrame()
                if not dfv.empty:
                    dfv = dfv.rename(columns={"variant": "Variante", "n": "Trades"})
                    if "win" in dfv.columns:
                        dfv["Win %"] = (dfv["win"].astype(float) * 100.0).round(1)
                    if "pnl" in dfv.columns:
                        dfv["PNL"] = dfv["pnl"].astype(float).round(2)
                    dfv = dfv[[c for c in ["Variante", "Win %", "PNL", "Trades"] if c in dfv.columns]]
                else:
                    dfv = _pd.DataFrame(columns=["Variante", "Win %", "PNL", "Trades"])
                legend = legend_compact(
                    [
                        ("Win% alto/PNL positivo = preferibles", "heat-strong"),
                        ("Intermedio = monitorear", "heat-mid"),
                        ("Débil = degradar/pausar", "heat-weak"),
                    ]
                )
                styled = pn.Column(
                    section("Experimentos — Resumen", "KPIs y desempeño de variantes (últ. horas)"),
                    kpi_cards,
                    legend,
                    heat_tabulator(dfv, height=300),
                    pn.layout.Divider(),
                    pn.pane.Markdown("#### Contenido original", css_classes=["tos-muted"]),
                    pane,
                    sizing_mode="stretch_width",
                )
                tab_items[idx] = (label, styled)
            except Exception:
                pass
        elif name_lower == "ops":
            try:
                def _metric(sql: str, default=0):
                    try:
                        df = _query(sql)
                        if df.empty:
                            return default
                        val = df.iloc[0, 0]
                        return float(val)
                    except Exception:
                        return default

                db_ok = _metric("SELECT 1", 1)
                delay_c = _metric(
                    "SELECT EXTRACT(EPOCH FROM (now()-COALESCE(MAX(ts), now())))/60 AS delay "
                    "FROM candles WHERE timeframe='1Min'",
                    0,
                )
                delay_f = _metric(
                    "SELECT EXTRACT(EPOCH FROM (now()-COALESCE(MAX(ts), now())))/60 AS delay "
                    "FROM v_features_latest WHERE timeframe='1Min'",
                    0,
                )
                alerts_recent = _metric(
                    "SELECT COUNT(*) FROM app_alerts WHERE ts >= now()-interval '2 hours'",
                    0,
                )
                kpis = pn.Row(
                    mini_kpi_card("DB", "OK" if db_ok == 1 else "FAIL", "", "Conectividad"),
                    mini_kpi_card("Candles delay", f"{delay_c:.1f}", "min", "Recencia 1m"),
                    mini_kpi_card("Features delay", f"{delay_f:.1f}", "min", "Recencia 1m"),
                    mini_kpi_card("Alertas 2h", int(alerts_recent), "", "Eventos recientes"),
                    css_classes=["tos-grid-gap"],
                )
                legend_ops = legend_compact(
                    [
                        ("Delay ≤ 15m sano", "go"),
                        ("> 15m revisar ingesta", "hold"),
                        ("DB FAIL o alertas ↑ investigar", "no"),
                    ]
                )
                styled = pn.Column(
                    section("Operaciones — Salud del sistema", "KPIs rápidos y herramientas"),
                    kpis,
                    legend_ops,
                    pn.layout.Divider(),
                    pn.pane.Markdown("#### Consola Ops (original)", css_classes=["tos-muted"]),
                    pane,
                    sizing_mode="stretch_width",
                )
                tab_items[idx] = (label, styled)
            except Exception:
                pass
        elif name_lower == "riesgo":
            try:
                risk_label = "Riesgo+"
                kelly_df = _query(
                    "SELECT kelly_frac FROM risk_kelly WHERE scope='global' "
                    "ORDER BY updated_at DESC LIMIT 1"
                )
                kelly_val = float(kelly_df.iloc[0]["kelly_frac"]) if not kelly_df.empty else 0.0
                regime_df = _query(
                    "SELECT regime FROM intermarket_regime ORDER BY asof DESC LIMIT 1"
                )
                regime = str(regime_df.iloc[0]["regime"]).upper() if not regime_df.empty else "NEUTRAL"
                slp_df = _query(
                    "SELECT mode FROM bt_slippage_log ORDER BY id DESC LIMIT 1"
                )
                slp_mode = slp_df.iloc[0]["mode"] if not slp_df.empty else "atr_rvol"
                kpis = pn.Row(
                    mini_kpi_card("Kelly f*", f"{kelly_val*100:.1f}", "%", "Fracción cap+damp"),
                    mini_kpi_card("Régimen", regime, "", "Intermarket"),
                    mini_kpi_card("Slippage", slp_mode, "", "Backtest"),
                    css_classes=["tos-grid-gap"],
                )
                legend_risk = legend_compact(
                    [
                        ("Kelly ↑ agresivo, ↓ conservador", "go"),
                        ("Neutral = sin cambios", "hold"),
                        ("Risk-off = endurecer umbrales", "no"),
                    ]
                )
                krows = _query(
                    "SELECT scope, lookback_days, n_trades, win_rate, kelly_frac, updated_at "
                    "FROM risk_kelly ORDER BY updated_at DESC LIMIT 50"
                )
                dfk = krows if isinstance(krows, _pd.DataFrame) else _pd.DataFrame()
                if not dfk.empty:
                    dfk = dfk.rename(
                        columns={
                            "scope": "Ámbito",
                            "lookback_days": "LB (d)",
                            "n_trades": "Trades",
                            "win_rate": "WinRate",
                            "kelly_frac": "Kelly f*",
                        }
                    )
                    dfk["WinRate"] = (dfk["WinRate"].astype(float) * 100).round(1)
                    dfk["Kelly f*"] = (dfk["Kelly f*"].astype(float) * 100).round(1)
                styled = pn.Column(
                    section("Riesgo+ — Resumen", "Kelly, Intermarket y Slippage"),
                    kpis,
                    legend_risk,
                    heat_tabulator(dfk, height=260),
                    pn.layout.Divider(),
                    pn.pane.Markdown("#### Panel original", css_classes=["tos-muted"]),
                    pane,
                    sizing_mode="stretch_width",
                )
                tab_items[idx] = (risk_label, styled)
            except Exception:
                pass
        elif "canary" in name_lower or "qa" in name_lower:
            try:
                def _count(sql: str, default=0):
                    df = _query(sql)
                    if isinstance(df, _pd.DataFrame) and not df.empty:
                        return float(df.iloc[0, 0])
                    return default

                active = _count(
                    "SELECT COUNT(*) FROM canary_rollouts WHERE status='active'", 0
                )
                reg_rate = _count(
                    "SELECT COALESCE(AVG(CASE WHEN passed THEN 1 ELSE 0 END),0) "
                    "FROM regression_runs WHERE ts >= now()-interval '1 day'",
                    0,
                )
                replays_done = _count(
                    "SELECT COUNT(*) FROM replay_jobs WHERE status='done' "
                    "AND finished_at >= now()-interval '1 day'",
                    0,
                )
                kpis = pn.Row(
                    mini_kpi_card("Canary activos", f"{int(active)}", "", "Stages corriendo"),
                    mini_kpi_card("Regresión % OK", f"{reg_rate*100:.0f}", "%", "Últimas 24h"),
                    mini_kpi_card("Replays día", f"{int(replays_done)}", "", "Completados"),
                    css_classes=["tos-grid-gap"],
                )
                legend_cq = legend_compact(
                    [
                        ("↑% OK = más confianza", "heat-strong"),
                        ("Intermedio = revisar casos", "heat-mid"),
                        ("Bajo = rollback", "heat-weak"),
                    ]
                )
                roll_df = _query(
                    "SELECT name, stage, percent, status, started_at, ended_at "
                    "FROM canary_rollouts ORDER BY id DESC LIMIT 50"
                )
                if isinstance(roll_df, _pd.DataFrame) and not roll_df.empty:
                    roll_df["percent"] = (roll_df["percent"].astype(float) * 100).round(0)
                tests_df = _query(
                    "SELECT ts, slug, passed FROM regression_runs ORDER BY id DESC LIMIT 50"
                )
                if isinstance(tests_df, _pd.DataFrame) and not tests_df.empty:
                    tests_df["OK %"] = tests_df["passed"].astype(int) * 100
                styled = pn.Column(
                    section("Canary & QA — Estado", "Rollouts, regresiones y replays"),
                    kpis,
                    legend_cq,
                    pn.pane.Markdown("**Rollouts**"),
                    heat_tabulator(roll_df, height=220),
                    pn.pane.Markdown("**Regresión (reciente)**", css_classes=["tos-tight"]),
                    heat_tabulator(tests_df, height=220),
                    pn.layout.Divider(),
                    pn.pane.Markdown("#### Panel original", css_classes=["tos-muted"]),
                    pane,
                    sizing_mode="stretch_width",
                )
                tab_items[idx] = (label, styled)
            except Exception:
                pass
except Exception:
    pass

def _kpi_card(title: str, value: str, color: str, note: str = "") -> pn.pane.HTML:
    bg = {"green": "#e8f5e9", "yellow": "#fffde7", "red": "#ffebee"}.get(color, "#eceff1")
    return pn.pane.HTML(
        f"""
        <div style="background:{bg};border-radius:10px;padding:12px;border:1px solid #e0e0e0;min-width:220px;">
          <div style="font-weight:600;margin-bottom:6px;">{title}</div>
          <div style="font-size:22px;font-weight:700;line-height:1.2;">{value}</div>
          <div style="font-size:12px;opacity:.75;margin-top:6px;">{note}</div>
        </div>
        """,
        margin=(0, 10, 10, 0),
    )


def _coerce_num(value: Any, default: float) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except Exception:
        return default


def _read_scalar(sql: str, default: Any = None) -> Any:
    try:
        df = _query(sql)
        if isinstance(df, pd.DataFrame) and not df.empty:
            return df.iloc[0, 0]
    except Exception as exc:
        log.debug("Checklist scalar fail (%s): %s", sql.split()[0], exc)
    return default


def morning_checklist() -> pn.Column:
    now = dt.datetime.utcnow()
    candles_delay_min = _coerce_num(
        _read_scalar(
            "SELECT EXTRACT(EPOCH FROM (NOW() - MAX(ts)))/60 FROM candles",
            None,
        ),
        9_999.0,
    )
    feats_delay_min = _coerce_num(
        _read_scalar(
            "SELECT EXTRACT(EPOCH FROM (NOW() - MAX(ts)))/60 FROM features",
            None,
        ),
        9_999.0,
    )
    alerts_2h = int(
        _coerce_num(
            _read_scalar("SELECT COUNT(*) FROM alerts WHERE ts > NOW() - INTERVAL '2 hours'", 0),
            0,
        )
    )
    auc = _read_scalar("SELECT auc FROM river_metrics ORDER BY ts DESC LIMIT 1", None)
    auc_val = _coerce_num(auc, float("nan"))
    canary_status = _read_scalar(
        "SELECT status FROM canary_state ORDER BY updated_at DESC LIMIT 1",
        "n/a",
    ) or "n/a"
    dh_warns = int(
        _coerce_num(
            _read_scalar(
                "SELECT COUNT(*) FROM data_health WHERE ts > NOW() - INTERVAL '12 hours' AND severity IN ('warning','error')",
                0,
            ),
            0,
        )
    )

    def _delay_color(minutes: float) -> str:
        if minutes != minutes:  # NaN
            return "yellow"
        if minutes <= 15:
            return "green"
        if minutes <= 60:
            return "yellow"
        return "red"

    auc_color = (
        "yellow"
        if auc_val != auc_val
        else ("green" if auc_val >= 0.55 else ("yellow" if auc_val >= 0.52 else "red"))
    )
    auc_text = "n/a" if auc_val != auc_val else f"{auc_val:.3f}"
    status_color = (
        "green"
        if str(canary_status).lower() in {"ok", "deploying", "rolled_back", "n/a"}
        else "yellow"
    )
    dh_color = "green" if dh_warns == 0 else ("yellow" if dh_warns <= 2 else "red")

    cards = pn.Row(
        _kpi_card("Candles delay", f"{candles_delay_min:.1f} min", _delay_color(candles_delay_min), "Recencia ideal <15m"),
        _kpi_card("Features delay", f"{feats_delay_min:.1f} min", _delay_color(feats_delay_min), "Recencia ideal <15m"),
        _kpi_card("Alertas 2h", f"{alerts_2h}", "green" if alerts_2h == 0 else ("yellow" if alerts_2h < 3 else "red"), "0 = limpio"),
        _kpi_card("Modelo AUC", auc_text, auc_color, "≥0.55 OK (depende del dataset)"),
        _kpi_card("Canary", str(canary_status).upper(), status_color, "ok/deploying/rolled_back"),
        _kpi_card("Data-Health", f"{dh_warns} warn", dh_color, "0 ideal"),
    )
    legend = pn.pane.Markdown(
        "##### Checklist de la Mañana  \n"
        "- **Verde** listo; **Amarillo** revisar; **Rojo** investigar antes de operar.  \n"
        "- Si *delay* >60m con mercado abierto ⇒ revisar scheduler/API.  \n"
        "- AUC bajo con más muestras puede indicar *drift*.  \n",
        margin=(0, 0, 8, 0),
    )
    timestamp = pn.pane.Markdown(f"*UTC ahora:* **{now.strftime('%Y-%m-%d %H:%M')}**", margin=(0, 0, 4, 0))
    return pn.Column(legend, cards, timestamp, sizing_mode="stretch_width")


try:
    _OPS_CHECKLIST_PANEL = morning_checklist()
except Exception as exc:  # pragma: no cover
    log.warning("Morning checklist no disponible: %s", exc)
    _OPS_CHECKLIST_PANEL = None


tabs = pn.Tabs(*tab_items, sizing_mode="stretch_width", css_classes=["tos-tabs"])
toolbar = pn.Row(btn_refresh, sizing_mode="stretch_width", css_classes=["tos-toolbar"])

if _OPS_CHECKLIST_PANEL is not None:
    try:
        tabs.append(("Ops — Morning Checklist", _OPS_CHECKLIST_PANEL))
    except Exception as exc:  # pragma: no cover
        log.debug("No se pudo agregar checklist a tabs: %s", exc)

dashboard = pn.Column(
    header,
    toolbar,
    legend_global,
    tabs,
    sizing_mode="stretch_width",
    css_classes=["tos-shell"],
)


def refresh_all(_: Any = None) -> None:
    refresh_core_tables()
    _refresh_alerts()
    refresh_risk_tables()
    _load_risk_limits_tables()
    refresh_params_table()
    refresh_backtests()
    refresh_reports_table()
    _refresh_reports()
    _refresh_learning()
    _refresh_universe()
    _load_strategy_state()
    _refresh_live_ops()
    _toggle_alert_callback()
    _exp_refresh()
    _refresh_canary()
    try:
        _refresh_tuner()
    except Exception:
        pass
    try:
        _refresh_ops()
    except Exception:
        pass


btn_refresh.on_click(refresh_all)
refresh_all()

dashboard.servable()
