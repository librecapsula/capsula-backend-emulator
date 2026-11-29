from __future__ import annotations

import logging
import os
import sys

import structlog


def setup(level: str = "INFO") -> None:
    json_mode = os.environ.get("CAPSULA_LOG_JSON") == "1"

    timestamper = structlog.processors.TimeStamper(fmt="iso")
    shared = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        timestamper,
    ]

    structlog.configure(
        processors=shared + [structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    renderer = (structlog.processors.JSONRenderer() if json_mode
                else structlog.dev.ConsoleRenderer(colors=False))
    def _brief(_, __, ev):
        """stdout: у http-записей без заголовков и тел (они — в файле журнала)."""
        if ev.get("event") == "http":
            for k in ("req", "resp", "query", "qid"):
                ev.pop(k, None)
        return ev

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            _brief,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    handlers = [handler]

    # Постоянный журнал: JSON-строки в CAPSULA_LOG_DIR/emulator.jsonl,
    # ротация в полночь UTC, хранение CAPSULA_LOG_RETENTION_DAYS дней.
    log_dir = os.environ.get("CAPSULA_LOG_DIR", "")
    if log_dir:
        from logging.handlers import TimedRotatingFileHandler
        os.makedirs(log_dir, exist_ok=True)
        days = int(os.environ.get("CAPSULA_LOG_RETENTION_DAYS", "30") or 30)
        fh = TimedRotatingFileHandler(os.path.join(log_dir, "emulator.jsonl"),
                                      when="midnight", utc=True,
                                      backupCount=days if days > 0 else 0,
                                      encoding="utf-8")
        fh.setFormatter(structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.format_exc_info,
                structlog.processors.JSONRenderer(ensure_ascii=False, default=repr),
            ],
        ))
        handlers.append(fh)

    root = logging.getLogger()
    root.handlers[:] = handlers
    root.setLevel(level)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)


def get_logger(name: str = "emu"):
    return structlog.get_logger(name)
