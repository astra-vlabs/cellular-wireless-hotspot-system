import threading

import requests

from logging_ import metrics_logger
from network import ics_manager
from network.powershell import run_powershell
from settings import load_config


class CellularMonitor:
    def __init__(self):
        cfg = load_config()
        self.adapter_name = cfg["cellular"]["adapter_name"]
        self.check_url = cfg["cellular"]["connectivity_check_url"]
        self.check_interval = cfg["cellular"]["check_interval_seconds"]
        self._stop_event = threading.Event()
        self._thread = None
        self._last_up = None

    def adapter_present(self):
        script = f"Get-NetAdapter -Name '{self.adapter_name}' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Status"
        ok, stdout, _ = run_powershell(script)
        return ok and stdout.strip().lower() == "up"

    def has_connectivity(self):
        try:
            resp = requests.get(self.check_url, timeout=5)
            return resp.status_code in (200, 204)
        except requests.RequestException:
            return False

    def recover(self):
        metrics_logger.log_system(f"Cellular link down, attempting recovery on '{self.adapter_name}'")
        result = ics_manager.restart_adapter(self.adapter_name)
        if result["ok"]:
            metrics_logger.log_system("Cellular adapter restarted")
        else:
            metrics_logger.log_system(f"Cellular adapter restart failed: {result['error']}")
        return result["ok"]

    def check_once(self):
        up = self.adapter_present() and self.has_connectivity()
        if up != self._last_up:
            metrics_logger.log_system(f"Cellular link is {'UP' if up else 'DOWN'}")
        if not up:
            self.recover()
        self._last_up = up
        return up

    def _loop(self):
        while not self._stop_event.is_set():
            try:
                self.check_once()
            except Exception as exc:
                metrics_logger.log_system(f"cellular monitor error: {exc}")
            self._stop_event.wait(self.check_interval)

    def start_background_thread(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="cellular-monitor")
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)


cellular_monitor = CellularMonitor()
