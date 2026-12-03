
import logging
import sys
from contextvars import ContextVar

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Inject the current request ID into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get("-")
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure consistent application logging without removing existing handlers."""

    numeric_level = getattr(logging, level.upper(), logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Reuse our existing handler to prevent duplicate log entries.
    handler_name = "documind_console_handler"

    handler = next(
        (
            existing
            for existing in root_logger.handlers
            if getattr(existing, "name", None) == handler_name
        ),
        None,
    )

    if handler is None:
        handler = logging.StreamHandler(sys.stdout)
        handler.name = handler_name
        handler.addFilter(RequestIdFilter())

        formatter = logging.Formatter(
            fmt=(
                "%(asctime)s | %(levelname)-8s | "
                "req=%(request_id)s | %(name)s | %(message)s"
            ),
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        root_logger.addHandler(handler)

    handler.setLevel(numeric_level)

    # Quiet noisy third-party loggers.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("pymongo").setLevel(logging.WARNING)
