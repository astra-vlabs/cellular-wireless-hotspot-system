import threading
from datetime import datetime, timedelta

from db import get_db
from logging_ import metrics_logger
from network import firewall_manager, ics_manager
from settings import load_config

DATETIME_FMT = "%Y-%m-%d %H:%M:%S"


def _parse(ts):
    return datetime.strptime(ts.split(".")[0], DATETIME_FMT)


class SessionManager:
    def __init__(self):
        cfg = load_config()
        self.idle_timeout = timedelta(minutes=cfg["session"]["idle_timeout_minutes"])
        self.max_duration = timedelta(hours=cfg["session"]["max_session_hours"])
        self.sweep_interval = cfg["session"]["arp_check_interval_seconds"]
        self.lan_interface_alias = cfg["network"]["lan_adapter_name"]
        self._stop_event = threading.Event()
        self._thread = None

    def start_session(self, user, ip_address):
        existing = self.get_active_session(ip_address)
        if existing:
            self.end_session(ip_address, "re-authenticated")

        mac = ics_manager.mac_for_ip(ip_address)
        db = get_db()
        db.execute(
            "INSERT INTO sessions (user_id, username, ip_address, mac_address) VALUES (?, ?, ?, ?)",
            (user["id"], user["username"], ip_address, mac),
        )
        db.commit()
        firewall_manager.allow_client(ip_address, self.lan_interface_alias)
        metrics_logger.log_login_success(user["username"], ip_address)

    def get_active_session(self, ip_address):
        db = get_db()
        row = db.execute(
            "SELECT * FROM sessions WHERE ip_address = ? AND active = 1 ORDER BY session_start DESC LIMIT 1",
            (ip_address,),
        ).fetchone()
        return dict(row) if row else None

    def touch(self, ip_address):
        db = get_db()
        db.execute(
            "UPDATE sessions SET last_seen = datetime('now') WHERE ip_address = ? AND active = 1",
            (ip_address,),
        )
        db.commit()

    def end_session(self, ip_address, reason):
        db = get_db()
        session = self.get_active_session(ip_address)
        if not session:
            return False
        db.execute(
            "UPDATE sessions SET active = 0, session_end = datetime('now'), end_reason = ? WHERE id = ?",
            (reason, session["id"]),
        )
        db.commit()
        firewall_manager.block_client(ip_address)
        metrics_logger.log_session_end(session["username"], ip_address, reason)
        return True

    def get_by_id(self, session_id):
        db = get_db()
        row = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return dict(row) if row else None

    def list_active(self):
        db = get_db()
        rows = db.execute(
            "SELECT * FROM sessions WHERE active = 1 ORDER BY session_start DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def sweep(self):
        now = datetime.now()
        arp_result = ics_manager.get_arp_table()
        known_ips = {e["ip"] for e in arp_result["entries"]} if arp_result["ok"] else None

        for session in self.list_active():
            last_seen = _parse(session["last_seen"])
            started = _parse(session["session_start"])

            if now - last_seen > self.idle_timeout:
                self.end_session(session["ip_address"], "idle_timeout")
                continue
            if now - started > self.max_duration:
                self.end_session(session["ip_address"], "max_duration_reached")
                continue
            if known_ips is not None and session["ip_address"] not in known_ips:
                self.end_session(session["ip_address"], "left_network")
                continue

    def revoke_all(self, reason="shutdown"):
        for session in self.list_active():
            self.end_session(session["ip_address"], reason)

    def _loop(self):
        while not self._stop_event.is_set():
            try:
                self.sweep()
            except Exception as exc:  # background thread must never die silently
                metrics_logger.log_system(f"session sweep error: {exc}")
            self._stop_event.wait(self.sweep_interval)

    def start_background_thread(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="session-sweeper")
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)


session_manager = SessionManager()
