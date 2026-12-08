import argparse
import signal
import sys

from app import create_app
from app.auth import service as auth_service
from app.session.manager import session_manager
from cellular.cellular_uplink import cellular_monitor
from db import init_db
from dns.dns_interceptor import dns_interceptor
from logging_ import metrics_logger
from network import firewall_manager, ics_manager
from settings import load_config


def bootstrap_admin():
    if not auth_service.any_admin_exists():
        print(
            "No admin user exists yet. Create one with:\n"
            "    python manage.py create-admin <username>\n"
        )


def setup_network(cfg):
    print("Checking cellular adapter connectivity...")
    if not cellular_monitor.adapter_present():
        metrics_logger.log_system(
            f"Cellular adapter '{cfg['cellular']['adapter_name']}' not detected"
        )
        print(f"  WARNING: adapter '{cfg['cellular']['adapter_name']}' not found or not up.")
    elif not cellular_monitor.has_connectivity():
        print("  WARNING: cellular adapter present but no internet connectivity yet.")
    else:
        print("  Cellular link OK.")

    print("Checking Internet Connection Sharing...")
    ics_status = ics_manager.get_ics_status(
        cfg["network"]["cellular_adapter_name"], cfg["network"]["lan_adapter_name"]
    )
    if ics_status["ok"]:
        print(f"  ICS status: {ics_status['adapters']}")
    else:
        print(f"  WARNING: could not read ICS status ({ics_status['error']}).")
        result = ics_manager.enable_ics(
            cfg["network"]["cellular_adapter_name"], cfg["network"]["lan_adapter_name"]
        )
        if result["ok"]:
            print("  ICS enabled.")
        else:
            print(f"  WARNING: could not enable ICS ({result['error']}).")

    print("Applying default firewall block rules...")
    fw_result = firewall_manager.setup_default_block(cfg["network"]["lan_adapter_name"])
    if fw_result["ok"]:
        print("  Firewall default-block rules applied.")
    else:
        print(f"  WARNING: firewall setup failed ({fw_result['error']}).")

    print("Starting DNS interceptor...")
    try:
        dns_interceptor.start()
        print(f"  DNS interceptor listening on {cfg['dns']['bind_ip']}:{cfg['dns']['bind_port']}.")
    except Exception as exc:
        print(f"  WARNING: DNS interceptor failed to start ({exc}).")


def shutdown(cfg, network_enabled):
    print("\nShutting down: revoking active sessions...")
    session_manager.revoke_all("shutdown")
    session_manager.stop()
    cellular_monitor.stop()
    if network_enabled:
        dns_interceptor.stop()
        firewall_manager.teardown()
    metrics_logger.log_system("System shut down cleanly")
    print("Shutdown complete.")
    sys.exit(0)


def main():
    parser = argparse.ArgumentParser(description="Wireless hotspot auth system")
    parser.add_argument(
        "--skip-network",
        action="store_true",
        help="Skip ICS/firewall/DNS/cellular orchestration (for developing/testing the Flask UI on a machine without the real hardware or admin rights)",
    )
    parser.add_argument(
        "--dev-server",
        action="store_true",
        help="Use Flask's built-in dev server (auto-reload) instead of the waitress production server",
    )
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()

    cfg = load_config()
    init_db()
    bootstrap_admin()

    host = args.host or cfg["flask"]["host"]
    port = args.port or cfg["flask"]["port"]

    if not args.skip_network:
        setup_network(cfg)
        session_manager.start_background_thread()
        cellular_monitor.start_background_thread()
    else:
        print("Skipping network/firewall/DNS/cellular orchestration (--skip-network).")

    def handle_signal(signum, frame):
        shutdown(cfg, network_enabled=not args.skip_network)

    signal.signal(signal.SIGINT, handle_signal)
    try:
        signal.signal(signal.SIGTERM, handle_signal)
    except (AttributeError, ValueError):
        pass

    flask_app = create_app()
    metrics_logger.log_system(f"Flask app starting on {host}:{port}")

    if args.dev_server:
        flask_app.run(host=host, port=port, debug=True, use_reloader=False)
    else:
        from waitress import serve

        serve(flask_app, host=host, port=port)


if __name__ == "__main__":
    main()
