"""
shared/logger.py — Centralised logging for the game and editor.

Usage:
    from shared.logger import get_logger
    log = get_logger(__name__)
    log.info("hello")
    log.error("oops", exc_info=True)

Call setup_logging() once at program entry (run_client.py / building_editor.py).
"""

import logging
import os
import signal
import sys
import traceback
from datetime import datetime
from typing import Optional

_LOG_DIR  = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'logs')
_LOG_FILE: Optional[str] = None


def setup_logging(app_name: str = 'game') -> str:
    """
    Initialise the root logger.  Call once at startup.

    Returns the path to the log file.
    """
    global _LOG_FILE

    os.makedirs(_LOG_DIR, exist_ok=True)
    stamp    = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_path = os.path.join(_LOG_DIR, f'{app_name}_{stamp}.log')
    _LOG_FILE = log_path

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    # ── File handler — full DEBUG detail ────────────────────────────────────
    fh = logging.FileHandler(log_path, encoding='utf-8')
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
        '%(asctime)s [%(levelname)s] %(name)s — %(message)s',
        datefmt='%H:%M:%S',
    ))

    # ── Console handler — WARNING and above ─────────────────────────────────
    sh = logging.StreamHandler(sys.stderr)
    sh.setLevel(logging.WARNING)
    sh.setFormatter(logging.Formatter('[%(levelname)s] %(name)s: %(message)s'))

    root.addHandler(fh)
    root.addHandler(sh)

    # ── Redirect uncaught exceptions → log file ──────────────────────────────
    def _excepthook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logging.critical(
            'Unhandled exception',
            exc_info=(exc_type, exc_value, exc_tb),
        )
        traceback.print_exception(exc_type, exc_value, exc_tb, file=sys.__stderr__)

    sys.excepthook = _excepthook

    # ── Catch native crashes (SIGABRT from numpy/pygame, SIGSEGV) ────────────
    # abort() sends SIGABRT — Python try/except cannot intercept it.
    # A signal handler lets us at least dump the Python stack before dying.
    def _crash_signal(signum, frame):
        sig_name = {signal.SIGABRT: 'SIGABRT', signal.SIGSEGV: 'SIGSEGV'}.get(signum, str(signum))
        with open(log_path, 'a', encoding='utf-8') as _f:
            _f.write(f'\n=== NATIVE CRASH ({sig_name}) ===\n')
            traceback.print_stack(frame, file=_f)
            _f.flush()
        # Re-raise with default handler so the OS can generate a crash report
        signal.signal(signum, signal.SIG_DFL)
        signal.raise_signal(signum)

    signal.signal(signal.SIGABRT, _crash_signal)
    try:
        signal.signal(signal.SIGSEGV, _crash_signal)
    except (OSError, ValueError):
        pass  # Some platforms don't allow SIGSEGV handler

    logging.info('=== %s started  log → %s ===', app_name.upper(), log_path)
    return log_path


def get_logger(name: str) -> logging.Logger:
    """Return a named child logger.  Works even before setup_logging()."""
    return logging.getLogger(name)


def log_path() -> Optional[str]:
    """Return the current log file path, or None if logging not yet set up."""
    return _LOG_FILE
