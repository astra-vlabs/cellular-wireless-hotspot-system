import os
import secrets

import yaml

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config", "config.yaml")

_config = None


def load_config():
    global _config
    if _config is not None:
        return _config

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    cfg["data"]["db_path"] = os.path.join(BASE_DIR, cfg["data"]["db_path"])
    cfg["data"]["logs_dir"] = os.path.join(BASE_DIR, cfg["data"]["logs_dir"])
    os.makedirs(os.path.dirname(cfg["data"]["db_path"]), exist_ok=True)
    os.makedirs(cfg["data"]["logs_dir"], exist_ok=True)

    if not cfg["flask"].get("secret_key"):
        secret_key_path = os.path.join(BASE_DIR, "data", ".secret_key")
        if os.path.exists(secret_key_path):
            with open(secret_key_path, "r", encoding="utf-8") as f:
                cfg["flask"]["secret_key"] = f.read().strip()
        else:
            key = secrets.token_hex(32)
            with open(secret_key_path, "w", encoding="utf-8") as f:
                f.write(key)
            cfg["flask"]["secret_key"] = key

    _config = cfg
    return _config
