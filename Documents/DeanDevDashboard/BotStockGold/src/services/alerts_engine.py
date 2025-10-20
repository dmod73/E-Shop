from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from db.supa import engine
from src.common.logging import setup_logger
from src.common.market_session import is_market_open

log = setup_logger("svc.alerts")


def _insert_alert(
    symbol: Optional[str],
    category: str,
    severity: str,
    title: str,
    message: str,
    dedup_key: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    params = {
        "symbol": symbol,
        "category": category,
        "severity": severity,
        "title": title,
        "message": message,
        "dedup_key": dedup_key,
        "payload": json.dumps(payload or {}),
    }
    update_sql = """
    UPDATE alerts
    SET ts = NOW(),
        category = :category,
        severity = :severity,
        title = :title,
        message = :message,
        payload = CAST(:payload AS JSONB),
        unread = true
    WHERE dedup_key = :dedup_key
    RETURNING id
    """
    insert_sql = """
    INSERT INTO alerts(symbol, category, severity, title, message, dedup_key, payload)
    VALUES (:symbol, :category, :severity, :title, :message, :dedup_key, CAST(:payload AS JSONB))
    """
    with engine().begin() as conn:
        if dedup_key:
            updated = conn.execute(text(update_sql), params).fetchone()
            if updated:
                return
        conn.execute(text(insert_sql), params)


def _latest_signals() -> List[Dict[str, Any]]:
    with engine().begin() as conn:
        rows = conn.execute(
            text(
                """
                SELECT symbol, ts, signal, reason, payload
                FROM v_signals_latest
                ORDER BY symbol
                """
            )
        ).mappings().all()
    return [dict(row) for row in rows]


def _risk_state() -> Dict[str, Any]:
    with engine().begin() as conn:
        pnl_row = conn.execute(text("SELECT pnl_pct FROM v_pnl_today")).fetchone()
        positions = conn.execute(
            text("SELECT COUNT(*) FROM v_exposure_by_symbol WHERE qty <> 0")
        ).scalar()
    return {
        "pnl_pct": float(pnl_row[0]) if pnl_row and pnl_row[0] is not None else None,
        "open_positions": int(positions or 0),
    }


def _data_health() -> List[str]:
    with engine().begin() as conn:
        missing = conn.execute(
            text(
                """
                SELECT symbol
                FROM symbols s
                LEFT JOIN v_candles_latest c
                  ON c.symbol = s.symbol AND c.timeframe = '1Min'
                WHERE c.ts IS NULL
                   OR c.ts < now() - interval '15 minutes'
                """
            )
        ).fetchall()
    return [row[0] for row in missing]


def run() -> None:
    if not is_market_open():
        _insert_alert(
            None,
            "system",
            "info",
            "Mercado cerrado",
            "La generación de señales/órdenes se encuentra pausada fuera de horario.",
            "system:market_closed",
        )
        return

    for signal in _latest_signals():
        sym = signal["symbol"]
        sig = signal["signal"]
        reason = signal.get("reason") or ""
        payload = signal
        if sig in {"BUY", "ADD", "SELL"}:
            severity = "success" if sig != "SELL" else "warn"
            _insert_alert(
                sym,
                "signal",
                severity,
                f"Señal {sig}",
                reason,
                f"signal:{sig}:{sym}",
                payload,
            )
        elif sig == "NO_ENTRY":
            _insert_alert(
                sym,
                "signal",
                "info",
                "Sin entrada",
                reason,
                f"signal:NO_ENTRY:{sym}",
                payload,
            )

    risk = _risk_state()
    pnl_pct = risk.get("pnl_pct")
    if pnl_pct is not None and pnl_pct <= -0.02:
        _insert_alert(
            None,
            "risk",
            "error",
            "Límite de pérdida diaria alcanzado",
            f"PnL día = {pnl_pct:.2%}. Sugerencia: detener compras.",
            "risk:daily_loss",
            risk,
        )

    for sym in _data_health():
        _insert_alert(
            sym,
            "data",
            "warn",
            "Velas 1Min atrasadas",
            "Sin barra 1Min en los últimos 15 minutos.",
            f"data:stale:{sym}",
        )

    log.info("Alert scan completed.")
