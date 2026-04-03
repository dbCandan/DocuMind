"""
DocuMind web sunucusu — bos port bulur, tarayiciyi acar.

start_web.bat tarafindan cagrilir; dogrudan: python run_web.py
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _bind_check(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def pick_port() -> int:
    """
    WEB_PORT ayarliysa once onu dene; doluysa 8765'ten itibaren bos port ara.
    """

    host = "127.0.0.1"
    raw = os.environ.get("WEB_PORT", "").strip()
    if raw:
        try:
            want = int(raw)
            if 1 <= want <= 65535 and _bind_check(host, want):
                return want
            print(
                f"[DocuMind] WEB_PORT={want} kullanilamiyor (dolu veya kapali). "
                "Bos port araniyor...\n"
            )
        except ValueError:
            print(f"[DocuMind] WEB_PORT gecersiz: {raw!r}. Varsayilan aralik kullaniliyor.\n")

    for port in range(8765, 8810):
        if _bind_check(host, port):
            return port

    raise SystemExit(
        "Uygun bos port bulunamadi (8765-8809). "
        "Eski DocuMind / uvicorn sureclerini Gorev Yoneticisinden kapatin."
    )


def main() -> None:
    os.chdir(ROOT)
    port = pick_port()
    url = f"http://127.0.0.1:{port}/"

    print()
    print("  ========================================")
    print("   DocuMind — Belgeden zekâya")
    print(f"   Adres: {url}")
    print("  ========================================")
    print("   Tarayici birkaç saniye icinde acilacak.")
    print("   Durdurmak icin: Ctrl+C")
    print("  ========================================")
    print()

    env = os.environ.copy()
    # DOCUMIND_LIVE_RELOAD=0 ise hem uvicorn --reload hem tarayici SSE kapali
    live = env.get("DOCUMIND_LIVE_RELOAD", "1") != "0"
    if live:
        env["DOCUMIND_LIVE_RELOAD"] = "1"
    else:
        env["DOCUMIND_LIVE_RELOAD"] = "0"

    if live:
        print("   Canli yenileme: acik (Python/static degisince sunucu + sayfa)")
    else:
        print("   Canli yenileme: kapali (DOCUMIND_LIVE_RELOAD=0)")
    print()

    def _open_browser() -> None:
        time.sleep(3.5)
        webbrowser.open(url)

    threading.Thread(target=_open_browser, daemon=True).start()

    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "web_app:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    if live:
        cmd.extend(["--reload", "--reload-dir", str(ROOT)])

    subprocess.run(cmd, cwd=ROOT, env=env, check=False)


if __name__ == "__main__":
    main()
