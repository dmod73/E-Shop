from __future__ import annotations

import os
import signal
import sys
import time

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from src.common.logging import setup_logger
from src.features.indicators_simple import run as job_indicators
from src.learning.build_features import run as job_build
from src.learning.river_score import run as job_score
from src.learning.river_train import run as job_train
from src.services.alpaca_snapshot import run as job_alpaca
from src.services.candles_ingest import run as job_candles
from src.services.cooldowns import cleanup as job_cooldown_cleanup
from src.services.execute_signals import run as job_execute
from src.services.finnhub_quotes import run as job_quotes
from src.services.position_sync import run as job_position_sync
from src.services.reconcile import run as job_reconcile
from src.services.risk_monitor import run as job_risk_monitor
from src.services.vix_regime import run as job_vix
from src.signals.signals_engine import run as job_signals
from src.config.settings import AUTO, RUNWIN
from src.common.market_hours import market_open_now

log = setup_logger("scheduler")

try:  # Fase 15: metrics server
    from src.app_boot import boot as _boot_metrics

    _boot_metrics()
except Exception:  # pragma: no cover - best effort
    log.exception("No se pudo iniciar metrics server")

INTERVAL_QUOTES = 60
INTERVAL_ALPACA = 180
INTERVAL_INDICATORS = 120
INTERVAL_SIGNALS = 150
INTERVAL_BUILD = 180
INTERVAL_TRAIN = 900
INTERVAL_SCORE = 180

_OFFHOURS_LAST_RUN = {"quotes": 0.0, "candles": 0.0}


def _offhours_period(kind: str) -> int:
    if RUNWIN is None:
        return 0
    if kind == "quotes":
        return max(0, int(getattr(RUNWIN, "OFFHOURS_QUOTES_PERIOD_SEC", 0)))
    if kind == "candles":
        return max(0, int(getattr(RUNWIN, "OFFHOURS_CANDLES_PERIOD_SEC", 0)))
    return 0


def _maybe_skip(kind: str) -> bool:
    if RUNWIN is None:
        return False
    if market_open_now(RUNWIN.TRADING_WINDOW):
        _OFFHOURS_LAST_RUN[kind] = 0.0
        return False
    period = _offhours_period(kind)
    if period <= 0:
        return False
    now = time.time()
    last = _OFFHOURS_LAST_RUN.get(kind, 0.0)
    if last and (now - last) < period:
        log.info("[scheduler:%s] off-hours skip (Δ=%.0fs < %ss)", kind, now - last, period)
        return True
    _OFFHOURS_LAST_RUN[kind] = now
    log.info("[scheduler:%s] off-hours run (period %ss)", kind, period)
    return False


try:
    _orig_job_quotes = job_quotes  # type: ignore

    def job_quotes(*args, **kwargs):  # type: ignore
        if _maybe_skip("quotes"):
            return None
        return _orig_job_quotes(*args, **kwargs)

except NameError:
    pass


try:
    _orig_job_candles = job_candles  # type: ignore

    def job_candles(*args, **kwargs):  # type: ignore
        if _maybe_skip("candles"):
            return None
        return _orig_job_candles(*args, **kwargs)

except NameError:
    pass


def _register_nightly_orchestrator(scheduler: BackgroundScheduler) -> None:
    if not AUTO.AUTO_NIGHTLY:
        log.info("AUTO_NIGHTLY=false → nightly_orchestrator no registrado.")
        return
    try:
        from src.services.nightly import run_nightly

        scheduler.add_job(
            run_nightly,
            CronTrigger(hour=2, minute=5),
            id="nightly_orchestrator",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        log.info("Job nightly_orchestrator registrado (02:05 UTC).")
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudo registrar nightly_orchestrator: %s", exc)


def main() -> None:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(job_quotes, "interval", seconds=INTERVAL_QUOTES, id="quotes")
    scheduler.add_job(job_alpaca, "interval", seconds=INTERVAL_ALPACA, id="alpaca")
    scheduler.add_job(job_indicators, "interval", seconds=INTERVAL_INDICATORS, id="indicators")
    scheduler.add_job(job_signals, "interval", seconds=INTERVAL_SIGNALS, id="signals")
    scheduler.add_job(job_build, "interval", seconds=INTERVAL_BUILD, id="features")
    scheduler.add_job(job_train, "interval", seconds=INTERVAL_TRAIN, id="train")
    scheduler.add_job(job_score, "interval", seconds=INTERVAL_SCORE, id="score")
    scheduler.add_job(lambda: job_candles("1Min"), "interval", seconds=240, id="candles_1m")
    scheduler.add_job(job_execute, "interval", seconds=210, id="exec_signals")
    scheduler.add_job(job_cooldown_cleanup, "interval", seconds=600, id="cooldowns_cleanup")

    try:
        sync_interval = int(os.getenv("SYNC_SEC", "120"))
        scheduler.add_job(job_position_sync, "interval", seconds=sync_interval, id="broker_sync")
        log.info("Job broker_sync registrado (%ss).", sync_interval)
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudo registrar job broker_sync: %s", exc)

    try:
        recon_interval = int(os.getenv("RECON_SEC", "300"))
        scheduler.add_job(job_reconcile, "interval", seconds=recon_interval, id="recon_check")
        log.info("Job recon_check registrado (%ss).", recon_interval)
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudo registrar job recon_check: %s", exc)

    try:
        vix_interval = int(os.getenv("VIX_REFRESH_SEC", "900"))
        scheduler.add_job(job_vix, "interval", seconds=vix_interval, id="vix_regime")
        log.info("Job vix_regime registrado (%ss).", vix_interval)
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudo registrar job vix_regime: %s", exc)

    try:
        from src.learning.trainer import run as _learn

        def _learn_1m():
            _learn(
                timeframe="1Min",
                scope="global:1Min",
                ewma_alpha=float(os.getenv("LEARN_ALPHA", "0.2")),
                label_lookback_days=int(os.getenv("LEARN_LOOKBACK_DAYS", "7")),
            )

        scheduler.add_job(
            _learn_1m,
            "interval",
            seconds=int(os.getenv("LEARN_SEC", "300")),
            id="learn_1m",
        )
        log.info("Job learn_1m registrado (%ss).", os.getenv("LEARN_SEC", "300"))
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudo registrar job learn_1m: %s", exc)

    try:
        risk_interval = int(os.getenv("RISK_MONITOR_SEC", "60"))
        scheduler.add_job(job_risk_monitor, "interval", seconds=risk_interval, id="risk_monitor")
        log.info("Job risk_monitor registrado (%ss).", risk_interval)
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudo registrar job risk_monitor: %s", exc)

    try:
        from src.services.reports_narrator import generate as _generate_report
        scheduler.add_job(
            lambda: _generate_report("daily"),
            "cron",
            hour=int(os.getenv("EOD_HOUR_ET", "16")),
            minute=int(os.getenv("EOD_MIN_ET", "10")),
            id="report_eod",
        )
        scheduler.add_job(
            lambda: _generate_report("weekly"),
            "cron",
            day_of_week="fri",
            hour=int(os.getenv("WEEKLY_HOUR_ET", "16")),
            minute=int(os.getenv("WEEKLY_MIN_ET", "20")),
            id="report_weekly",
        )
        log.info("Jobs report_eod y report_weekly registrados.")
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudieron registrar jobs de reportes: %s", exc)

    try:
        alerts_interval = int(os.getenv("ALERTS_REFRESH_SEC", "60"))
        scheduler.add_job(
            lambda: __import__("src.services.alerts_engine", fromlist=["run"]).run(),
            "interval",
            seconds=alerts_interval,
            id="alerts_scan",
        )
        log.info("Job alerts_scan registrado (%ss).", alerts_interval)
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudo registrar job alerts_scan: %s", exc)

    try:
        from src.experiments.shadow_engine import run as _shadow_run
        from src.experiments.bandit import allocate as _bandit_alloc
        from src.services.data_health import run as _data_health_run

        scheduler.add_job(
            lambda: _shadow_run("1Min"),
            "interval",
            seconds=int(os.getenv("SHADOW_SEC", "180")),
            id="shadow_1m",
        )
        scheduler.add_job(
            lambda: _bandit_alloc(float(os.getenv("BANDIT_EPS", "0.1"))),
            "interval",
            seconds=int(os.getenv("BANDIT_SEC", "600")),
            id="bandit_alloc",
        )
        scheduler.add_job(
            _data_health_run,
            "interval",
            seconds=int(os.getenv("DATA_HEALTH_SEC", "300")),
            id="data_health",
        )
        log.info("Jobs fase 10: shadow_1m, bandit_alloc, data_health.")
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudieron registrar jobs fase 10: %s", exc)

    try:
        from src.experiments.gating_orchestrator import run as _gate_run
        from src.experiments.experiments_report import generate as _exp_report

        scheduler.add_job(
            _gate_run,
            "interval",
            seconds=int(os.getenv("GATE_SEC", "600")),
            id="gate_auto",
        )
        scheduler.add_job(
            _exp_report,
            "cron",
            minute=int(os.getenv("EXP_REPORT_MIN", "5")),
            id="exp_report_hourly",
        )
        log.info("Jobs fase 11: gate_auto, exp_report_hourly.")
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudieron registrar jobs fase 11: %s", exc)

    try:
        from src.canary.orchestrator import deploy as _canary_deploy
        from src.qa.regression_runner import run_all as _reg_run
        from src.qa.replay_runner import run_queue as _replay_queue

        scheduler.add_job(
            lambda: _canary_deploy(os.getenv("CANARY_BUNDLE", "BASE")),
            "interval",
            seconds=int(os.getenv("CANARY_SEC", "900")),
            id="canary_deploy",
        )
        scheduler.add_job(
            _reg_run,
            "cron",
            minute=int(os.getenv("REG_MIN", "10")),
            id="reg_hourly",
        )
        scheduler.add_job(
            _replay_queue,
            "interval",
            seconds=int(os.getenv("REPLAY_SEC", "900")),
            id="replay_queue",
        )
        log.info("Jobs fase 13: canary_deploy, reg_hourly, replay_queue.")
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudieron registrar jobs fase 13: %s", exc)

    try:
        from src.tuner.bayes_tuner import run as _tuner_run

        scheduler.add_job(
            lambda: _tuner_run(
                n_folds=int(os.getenv("TUNER_FOLDS", "3")),
                train_days=int(os.getenv("TUNER_TRAIN_D", "20")),
                test_days=int(os.getenv("TUNER_TEST_D", "5")),
                max_evals=int(os.getenv("TUNER_EVALS", "40")),
            ),
            "cron",
            hour=int(os.getenv("TUNER_HOUR", "2")),
            minute=int(os.getenv("TUNER_MIN", "15")),
            id="tuner_nightly",
        )
        log.info("Job fase 14: tuner_nightly registrado.")
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudo registrar job fase 14: %s", exc)

    try:
        from src.ops.health import run_all as _ops_health
        from src.ops.alerts import ruleset as _ops_alerts
        from src.ops.backup import pg_dump_snapshot as _ops_backup
        from src.ops.backup import retention_cleanup as _ops_retention

        scheduler.add_job(
            _ops_health,
            "interval",
            seconds=int(os.getenv("HEALTH_SEC", "300")),
            id="ops_health",
        )
        scheduler.add_job(
            _ops_alerts,
            "interval",
            seconds=int(os.getenv("ALERTS_SEC", "600")),
            id="ops_alerts",
        )
        scheduler.add_job(
            _ops_backup,
            "cron",
            hour=int(os.getenv("BACKUP_HOUR", "2")),
            minute=int(os.getenv("BACKUP_MIN", "40")),
            id="ops_backup",
        )
        scheduler.add_job(
            _ops_retention,
            "cron",
            hour=int(os.getenv("RET_HOUR", "3")),
            minute=int(os.getenv("RET_MIN", "0")),
            id="ops_retention",
        )
        log.info("Jobs fase 15: ops_health, ops_alerts, ops_backup, ops_retention.")
    except Exception as exc:  # pragma: no cover
        log.exception("No se pudieron registrar jobs fase 15: %s", exc)

    _register_nightly_orchestrator(scheduler)

    log.info("Iniciando scheduler... (Ctrl+C para salir)")
    scheduler.start()

    def shutdown(_sig, _frm):
        log.info("Deteniendo scheduler...")
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    while True:
        time.sleep(1)


if __name__ == "__main__":
    main()
