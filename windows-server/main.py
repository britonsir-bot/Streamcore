from __future__ import annotations
import sys, threading, logging, shutil
from pathlib import Path
import yaml, uvicorn
from PySide6.QtWidgets import QApplication, QMessageBox
from server_core import create_app, initialize_db, find_vlc
from security import validate_server_binding
from desktop import MainWindow

ROOT = Path(__file__).resolve().parent

def main():
    app = QApplication(sys.argv)
    try:
        cfg_path = ROOT / "config.yaml"
        if not cfg_path.exists():
            cfg_path.write_text((ROOT / "config.example.yaml").read_text(encoding="utf-8"), encoding="utf-8")
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        for folder in ("data", "data/thumbnails", "logs"):
            (ROOT / folder).mkdir(parents=True, exist_ok=True)
        server_cfg = cfg.get("server", {})
        configured_host = server_cfg.get("host")
        if configured_host:
            host = str(configured_host)
        else:
            host = "0.0.0.0" if server_cfg.get("lan_enabled", False) else "127.0.0.1"
        # Validate the security boundary before touching the database or starting workers.
        validate_server_binding(host, cfg)
        db_path = ROOT / cfg.get("paths", {}).get("database", "data/streamcore.db")
        initialize_db(db_path)
        port = int(server_cfg.get("port", 8765))
        api = uvicorn.Server(uvicorn.Config(create_app(cfg, ROOT, db_path), host=host, port=port, log_level="warning"))
        thread = threading.Thread(target=api.run, daemon=True, name="StreamCore-API")
        thread.start()
        window = MainWindow(cfg, ROOT, find_vlc(cfg.get("vlc", {}).get("executable", "auto")), host, port)
        window.show()
        code = app.exec()
        api.should_exit = True
        thread.join(timeout=5)
        return code
    except Exception as exc:
        QMessageBox.critical(None, "StreamCore startup error", str(exc))
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
