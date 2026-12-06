import http.client
import logging
import sys
import time
from pathlib import Path

import uvicorn
import uvicorn.main
from uvicorn._subprocess import get_subprocess
from uvicorn.supervisors import ChangeReload


logger = logging.getLogger("uvicorn.error")
BACKEND_DIR = Path(__file__).resolve().parent
APP_DIR = BACKEND_DIR / "app"
STARTUP_READY_TIMEOUT_SECONDS = 90


class StartupAwareReload(ChangeReload):
    def restart(self) -> None:
        if sys.platform != "win32":
            super().restart()
            return

        process = self.process
        if not process.is_alive():
            process.join()
            self._start_replacement()
            return

        if not self._wait_for_application_ready():
            if not process.is_alive():
                process.join()
                self._start_replacement()
            else:
                logger.warning(
                    "Deferring reload because the backend worker has not become ready; "
                    "a later source change will retry."
                )
            return

        super().restart()

    def _wait_for_application_ready(self) -> bool:
        host = self.config.host
        if host in {"0.0.0.0", ""}:
            host = "127.0.0.1"
        elif host == "::":
            host = "::1"

        deadline = time.monotonic() + STARTUP_READY_TIMEOUT_SECONDS
        while self.process.is_alive() and time.monotonic() < deadline:
            connection = http.client.HTTPConnection(host, self.config.port, timeout=0.5)
            try:
                connection.request("GET", "/health", headers={"Connection": "close"})
                if connection.getresponse().status == 200:
                    return True
            except (OSError, http.client.HTTPException):
                pass
            finally:
                connection.close()
            time.sleep(0.1)
        return False

    def _start_replacement(self) -> None:
        self.process = get_subprocess(
            config=self.config,
            target=self.target,
            sockets=self.sockets,
        )
        self.process.start()


uvicorn.main.ChangeReload = StartupAwareReload


def main() -> None:
    uvicorn.run(
        "app.main:app",
        app_dir=str(BACKEND_DIR),
        host="127.0.0.1",
        port=8000,
        reload=True,
        reload_dirs=[str(APP_DIR)],
        reload_includes=["*.py"],
        reload_delay=1.0,
    )


if __name__ == "__main__":
    main()
