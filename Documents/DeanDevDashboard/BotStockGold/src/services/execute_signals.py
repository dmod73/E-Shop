from __future__ import annotations

from math import floor
from typing import Any, Dict, List, Tuple

from psycopg2.extras import Json
from sqlalchemy import text

from db.supa import engine
from src.common.logging import setup_logger
from src.common.state import get_mode
from src.execution.order_router import account, post_order
from src.execution.risk import load_risk
from src.strategy.params import load_with_vix
from src.risk.exposure import portfolio_exposure
from src.risk.gates import validate_open
from src.risk.runtime import set_cooldown
from src.risk.sizing import volatility_position_size
from src.services import cooldowns as cooldown_service
from src.services.journal import explain_exec

log = setup_logger("exec.signals")

try:
    from src.config.settings import RUNWIN
    from src.common.market_hours import market_open_now
except Exception:  # pragma: no cover - fallback when settings not available
    RUNWIN = None

    def market_open_now(*_args, **_kwargs) -> bool:
        return True


def _trading_window_allows(side: str) -> Tuple[bool, str]:
    if RUNWIN is None:
        return True, ""
    if RUNWIN.EXEC_DRY_RUN:
        return True, "exec_dry_run"
    if side in ("BUY", "ADD") and not RUNWIN.ALLOW_BUY:
        return False, "runwin.allow_buy=false"
    if side == "SELL" and not RUNWIN.ALLOW_SELL:
        return False, "runwin.allow_sell=false"
    if not market_open_now(RUNWIN.TRADING_WINDOW):
        return False, f"ventana {RUNWIN.TRADING_WINDOW} cerrada"
    return True, ""


def _alert_exec(symbol: str, side: str, sent: bool, reason: str) -> None:
    try:
        with engine().begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO alerts(symbol, category, severity, title, message, dedup_key, payload)
                    VALUES (:symbol, 'exec', :severity, :title, :message, :dedup_key, CAST(:payload AS JSONB))
                    """
                ),
                {
                    "symbol": symbol,
                    "severity": "success" if sent else "warn",
                    "title": f"Orden {'enviada' if sent else 'simulada'} {side}",
                    "message": reason or "",
                    "dedup_key": f"exec:{'sent' if sent else 'sim'}:{side}:{symbol}",
                    "payload": Json(
                        {"symbol": symbol, "side": side, "sent": sent, "reason": reason}
                    ),
                },
            )
    except Exception as exc:  # pragma: no cover - logging only
        log.exception("alert_exec error: %s", exc)


def _latest_price(symbol: str) -> float | None:
    with engine().begin() as conn:
        price = conn.execute(
            text("SELECT last FROM v_quotes_latest WHERE symbol = :symbol"),
            {"symbol": symbol},
        ).scalar()
    return float(price) if price is not None else None


def _coerce_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _position_qty(symbol: str) -> float:
    with engine().begin() as conn:
        qty = conn.execute(
            text("SELECT COALESCE(SUM(qty), 0) FROM positions WHERE symbol = :symbol"),
            {"symbol": symbol},
        ).scalar()
    return float(qty or 0)


def _symbol_sector(symbol: str) -> str | None:
    with engine().begin() as conn:
        row = conn.execute(
            text("SELECT sector FROM symbols_meta WHERE symbol = :symbol"),
            {"symbol": symbol},
        ).fetchone()
    if row and row[0]:
        return row[0]
    return None


def _pnl_today_pct() -> float | None:
    with engine().begin() as conn:
        row = conn.execute(text("SELECT pnl_pct FROM v_pnl_today")).fetchone()
    if row and row[0] is not None:
        return float(row[0])
    return None


def _record_order(order_payload: Dict[str, Any], side: str) -> None:
    sql = """
    INSERT INTO orders(
        account_id,
        broker_order_id,
        symbol,
        side,
        qty,
        type,
        limit_price,
        stop_price,
        status,
        submitted_at,
        raw,
        created_at,
        updated_at
    ) VALUES (
        :account_id,
        :broker_order_id,
        :symbol,
        :side,
        :qty,
        :type,
        :limit_price,
        :stop_price,
        :status,
        :submitted_at,
        CAST(:raw AS JSONB),
        now(),
        now()
    )
    """

    with engine().begin() as conn:
        conn.execute(
            text(sql),
            {
                "account_id": order_payload.get("account_id"),
                "broker_order_id": order_payload.get("id"),
                "symbol": order_payload.get("symbol"),
                "side": side,
                "qty": float(order_payload.get("qty") or 0),
                "type": order_payload.get("type"),
                "limit_price": order_payload.get("limit_price"),
                "stop_price": order_payload.get("stop_price"),
                "status": order_payload.get("status"),
                "submitted_at": order_payload.get("submitted_at"),
                "raw": Json(order_payload),
            },
        )


def _plan_order(
    symbol: str,
    side: str,
    price: float,
    equity: float,
    cfg,
    params: Dict[str, Any],
    timeframe: str,
) -> Dict[str, Any] | None:
    if price is None or price <= 0:
        return None
    if side in ("BUY", "ADD"):
        risk_pct = _coerce_float(params.get("RISK_PCT"), cfg.max_equity_risk)
        template_name = str(params.get("RISK_TEMPLATE", "DEFAULT"))
        sizing = volatility_position_size(
            symbol,
            entry_px=float(price),
            risk_pct=risk_pct,
            equity=equity,
            timeframe=timeframe,
            tpl=template_name,
        )
        qty = max(cfg.min_qty, int(sizing["qty"]))
        if qty <= 0:
            return None
        stop_price = round(float(sizing["stop"]), 2)
        target_price = round(float(sizing["target"]), 2)
        order = {
            "symbol": symbol,
            "side": "buy",
            "type": "market",
            "time_in_force": "day",
            "qty": str(qty),
            "order_class": "bracket",
            "take_profit": {"limit_price": str(target_price)},
            "stop_loss": {"stop_price": str(stop_price)},
        }
        if sizing.get("trail_atr") is not None:
            order["trail_atr"] = sizing["trail_atr"]
        return order

    risk_per_share = price * cfg.sl_pct
    capital_risk = equity * cfg.max_equity_risk
    qty = max(cfg.min_qty, floor(capital_risk / max(risk_per_share, 1e-6)))
    if qty <= 0:
        return None

    tp = round(price * (1 + cfg.tp_pct), 2)
    sl = round(price * (1 - cfg.sl_pct), 2)

    return {
        "symbol": symbol,
        "side": "sell",
        "type": "market",
        "time_in_force": "day",
        "qty": str(qty),
        "order_class": "bracket",
        "take_profit": {"limit_price": str(tp)},
        "stop_loss": {"stop_price": str(sl)},
    }


def _gates_allow(
    symbol: str,
    side: str,
    cfg,
    planned_notional: float | None = None,
    sector: str | None = None,
) -> Tuple[bool, str]:
    pnl = _pnl_today_pct()
    if pnl is not None and pnl <= -cfg.daily_loss_limit_pct:
        return False, f"PnL diario {pnl:.3%} <= limite {-cfg.daily_loss_limit_pct:.1%}"

    if side == "SELL":
        return cfg.allow_sell, "SELL permitido" if cfg.allow_sell else "SELL bloqueado por config"

    with engine().begin() as conn:
        cool = conn.execute(
            text("SELECT until FROM cooldowns WHERE symbol = :symbol AND until > now()"),
            {"symbol": symbol},
        ).fetchone()
    if cool:
        return False, f"Cooldown legado activo hasta {cool[0]}"

    if planned_notional is not None:
        ok, message = validate_open(symbol, sector, planned_notional)
        if not ok:
            return False, message

    return True, "OK"


def run() -> None:
    cfg = load_risk()
    acct = account()
    equity_account = float(acct.get("equity") or 0.0)
    if equity_account <= 0:
        equity_account, _, _, _ = portfolio_exposure()
    mode = get_mode()
    log.info("Modo estrategia actual: %s", mode)

    with engine().begin() as conn:
        signals = conn.execute(
            text(
                """
                SELECT symbol, ts, signal, reason
                FROM v_signals_latest
                ORDER BY symbol
                """
            )
        ).fetchall()

    timeframe = "1Min"
    params_dict = load_with_vix(f"timeframe:{timeframe}")
    cooldown_minutes_param = int(
        _coerce_float(params_dict.get("COOLDOWN_MIN"), cfg.cooldown_minutes)
    )

    planned: List[Dict[str, Any]] = []

    for symbol, ts, signal, reason in signals:
        price = _latest_price(symbol)
        has_position = _position_qty(symbol) > 0

        if signal == "BUY" and cfg.allow_buy and not has_position:
            side = "BUY"
        elif signal == "ADD" and cfg.allow_buy and has_position:
            side = "ADD"
        elif signal == "SELL" and cfg.allow_sell and has_position:
            side = "SELL"
        else:
            continue

        sector = _symbol_sector(symbol)
        if side in ("BUY", "ADD"):
            equity_for_plan, _, _, _ = portfolio_exposure()
            if equity_for_plan <= 0:
                equity_for_plan = equity_account or 100000.0
        else:
            equity_for_plan = equity_account or 100000.0

        payload = _plan_order(
            symbol,
            side,
            price,
            equity_for_plan,
            cfg,
            params_dict,
            timeframe,
        )
        if not payload:
            log.warning("%s: no se pudo planificar orden (precio/qty invalidos).", symbol)
            continue

        qty_float = _coerce_float(payload.get("qty"), 0.0)
        planned_notional = qty_float * float(price or 0.0)
        allowed, why = _gates_allow(
            symbol,
            side,
            cfg,
            planned_notional=planned_notional if side in ("BUY", "ADD") else None,
            sector=sector,
        )
        if not allowed:
            log.info("%s %s bloqueado: %s", symbol, side, why)
            continue

        reason_text = reason or why

        record = {
            "symbol": symbol,
            "side": side,
            "price": price,
            "qty": payload["qty"],
            "tp": payload["take_profit"]["limit_price"],
            "sl": payload["stop_loss"]["stop_price"],
            "ts": ts,
            "reason": reason_text,
            "sent": False,
        }

        if mode == "OFF":
            log.info("%s %s bloqueado: modo OFF (%s)", symbol, side, reason_text)
            continue

        if mode == "SIM":
            sim_reason = f"{reason_text} (modo SIM)"
            log.info("%s %s simulada (modo SIM): %s", symbol, side, sim_reason)
            record["reason"] = sim_reason
            planned.append(record)
            _alert_exec(symbol, side, False, sim_reason)
            explain_exec(
                symbol,
                side,
                float(record["qty"]),
                float(price or 0.0),
                False,
                sim_reason,
            )
            if side == "SELL":
                set_cooldown(symbol, cooldown_minutes_param, "Salida/stop; enfriar simbolo")
            continue

        if cfg.dry_run:
            log.info("[DRY-RUN] %s %s -> %s (%s)", symbol, side, payload, why)
            dry_reason = f"{reason_text} (dry-run)"
            record["reason"] = dry_reason
            planned.append(record)
            _alert_exec(symbol, side, False, dry_reason)
            explain_exec(
                symbol,
                side,
                float(record["qty"]),
                float(price or 0.0),
                False,
                dry_reason,
            )
            if side == "SELL":
                set_cooldown(symbol, cooldown_minutes_param, "Salida/stop; enfriar simbolo")
        else:
            window_ok, window_reason = _trading_window_allows(side)
            if not window_ok:
                block_reason = f"{reason_text} ({window_reason})"
                record["reason"] = block_reason
                planned.append(record)
                log.info("%s %s bloqueado por guardia de ventana: %s", symbol, side, window_reason)
                _alert_exec(symbol, side, False, block_reason)
                continue
            try:
                response = post_order(payload)
                _record_order(response, payload["side"])
                record["sent"] = True
                log.info("Orden enviada %s %s id=%s", symbol, side, response.get("id"))
                planned.append(record)
                _alert_exec(symbol, side, True, reason_text)
                explain_exec(
                    symbol,
                    side,
                    float(record["qty"]),
                    float(price or 0.0),
                    True,
                    reason_text,
                )
                if side == "SELL":
                    set_cooldown(symbol, cooldown_minutes_param, "Salida/stop; enfriar simbolo")
                    cooldown_service.add(symbol, cfg.cooldown_minutes, "Salida por SELL")
            except Exception as exc:  # pragma: no cover - externo
                log.exception("Error enviando orden %s: %s", symbol, exc)

    if planned:
        with engine().begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS exec_plans (
                        symbol TEXT,
                        ts TIMESTAMPTZ,
                        side TEXT,
                        price NUMERIC,
                        qty NUMERIC,
                        tp NUMERIC,
                        sl NUMERIC,
                        reason TEXT,
                        created_at TIMESTAMPTZ DEFAULT now()
                    )
                    """
                )
            )
        with engine().begin() as conn:
            conn.execute(text("DELETE FROM exec_plans WHERE created_at < now() - interval '1 day'"))
            for plan in planned:
                conn.execute(
                    text(
                        """
                        INSERT INTO exec_plans(symbol, ts, side, price, qty, tp, sl, reason)
                        VALUES (:symbol, :ts, :side, :price, :qty, :tp, :sl, :reason)
                        """
                    ),
                    plan,
                )


if __name__ == "__main__":
    run()

# === Fase 9: probabilidad de exito (opcional) ===
def _predict_prob_win(symbol: str, timeframe: str, features: Dict[str, Any]) -> float:
    try:
        from src.learning.model import row_to_features
        from src.learning.serde import loads_model
    except Exception:
        return 0.5

    scope = f"global:{timeframe}"
    try:
        with engine().begin() as conn:
            row = conn.execute(
                text("SELECT blob FROM learning_models WHERE scope = :scope"),
                {"scope": scope},
            ).fetchone()
        if not row or not row[0]:
            return 0.5
        model = loads_model(bytes(row[0]))
        vector = row_to_features(features)
        raw_pred = (
            model.predict_proba_one(vector)
            if hasattr(model, "predict_proba_one")
            else model.predict_one(vector)
        )
        if isinstance(raw_pred, dict):
            return float(raw_pred.get(True, raw_pred.get(1, 0.5)))
        return float(raw_pred)
    except Exception:
        return 0.5


# === Fase 10: selección de variante por símbolo (bandit) ===
def _variant_for_symbol(symbol: str) -> str:
    try:
        with engine().begin() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT variant
                    FROM exp_bandit_alloc
                    WHERE symbol = :symbol
                    ORDER BY updated_at DESC, weight DESC
                    LIMIT 1
                    """
                ),
                {"symbol": symbol},
            ).fetchone()
        if row:
            return row[0]
    except Exception:  # pragma: no cover - resiliencia
        log.exception("Fase10 variant lookup falló para %s", symbol)
    return "BASE"


# Uso sugerido dentro de run():
#   variant = _variant_for_symbol(sym)
#   base_params = load_params(f"timeframe:{tf}")
#   overrides = None
#   with engine().begin() as conn:
#       overrides = conn.execute(
#           text("SELECT params FROM exp_variants WHERE name = :name"),
#           {"name": variant},
#       ).scalar()
#   params = {**base_params, **(overrides or {})}
#   # El motor shadow se ejecuta por scheduler para todas las variantes.


# === Fase 10: al confirmar fill, llamar TCA ===
def _record_tca_fill(**kwargs: Any) -> None:
    try:
        from src.execution.tca import record as _tca_record  # import diferido
    except Exception:  # pragma: no cover - dependencia opcional
        return
    _tca_record(**kwargs)


# Tras obtener 'res' del broker:
# _record_tca_fill(
#     order_id = res.get("id") or res.get("client_order_id"),
#     symbol   = sym,
#     side     = plan["side"],
#     ts_submit= res.get("submitted_at") or datetime.utcnow(),
#     ts_fill  = res.get("filled_at") or datetime.utcnow(),
#     px_submit= float(price),
#     bid      = float(mkt.get("bid") or 0),
#     ask      = float(mkt.get("ask") or 0),
#     px_fill  = float(res.get("filled_avg_price") or price),
#     qty      = int(plan["qty"]),
# )
