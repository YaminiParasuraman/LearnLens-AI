from types import SimpleNamespace
from unittest.mock import Mock, patch

from dev_server import StartupAwareReload
from uvicorn.supervisors import ChangeReload


def _reload_with_live_worker():
    reloader = object.__new__(StartupAwareReload)
    reloader.process = Mock()
    reloader.process.is_alive.return_value = True
    reloader.config = SimpleNamespace(host="127.0.0.1", port=8000)
    return reloader


def test_reload_waits_if_worker_is_still_starting():
    reloader = _reload_with_live_worker()

    with (
        patch("dev_server.sys.platform", "win32"),
        patch.object(reloader, "_wait_for_application_ready", return_value=False),
        patch.object(ChangeReload, "restart") as restart,
    ):
        reloader.restart()

    restart.assert_not_called()
    reloader.process.is_alive.assert_called()


def test_reload_restarts_a_ready_worker():
    reloader = _reload_with_live_worker()

    with (
        patch("dev_server.sys.platform", "win32"),
        patch.object(reloader, "_wait_for_application_ready", return_value=True),
        patch.object(ChangeReload, "restart") as restart,
    ):
        reloader.restart()

    restart.assert_called_once_with()
