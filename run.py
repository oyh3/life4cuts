#!/usr/bin/env python3
"""
인생네컷 마스터 런처
FastAPI 서버와 Tkinter 운영자 관리창을 실행합니다.
HTTP 모드 (기본) 및 HTTPS 모드를 지원합니다.
"""

import os
import sys
import time
import socket
import argparse
import threading
import uvicorn
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from server import app, get_local_ip, update_server_protocol, update_server_port
from admin_app import Life4CutAdminApp
from ssl_helper import generate_self_signed_cert

def run_uvicorn_server(cert_file, key_file, port: int):
    """FastAPI uvicorn 서버 실행"""
    config_kwargs = {
        "app": app,
        "host": "0.0.0.0",
        "port": port,
        "log_level": "info"
    }

    if cert_file and key_file and os.path.exists(cert_file) and os.path.exists(key_file):
        config_kwargs["ssl_certfile"] = cert_file
        config_kwargs["ssl_keyfile"] = key_file

    config = uvicorn.Config(**config_kwargs)
    server = uvicorn.Server(config)
    server.run()

def main():
    parser = argparse.ArgumentParser(description="인생네컷 마스터 런처")
    parser.add_argument("--https", action="store_true", help="HTTPS 자체 서명 SSL 모드로 실행")
    parser.add_argument("--port", type=int, default=8000, help="서버 포트 (기본: 8000)")
    parser.add_argument("--cli", action="store_true", help="GUI 대신 CLI(터미널) 모드로 실행")
    args = parser.parse_args()

    local_ip = get_local_ip()
    port = args.port

    cert_file, key_file = None, None
    if args.https:
        cert_file, key_file = generate_self_signed_cert(BASE_DIR, local_ip)
        protocol = "https"
    else:
        protocol = "http"

    update_server_protocol(protocol)
    update_server_port(port)

    tablet_url = f"{protocol}://{local_ip}:{port}"
    admin_server_url = f"{protocol}://127.0.0.1:{port}"

    print("=" * 65)
    print("        📸 인생네컷 시스템 📸")
    print("=" * 65)
    print(f"[*] 접속 모드: {protocol.upper()}")
    print(f"[*] 실행 포트: {port}")
    print(f"[*] 태블릿 접속 주소: {tablet_url}")
    print("=" * 65)
    print("💡 [태블릿 카메라 권한 완벽 해결 팁]")
    if protocol == "http":
        print(f" 1. 태블릿 크롬(Chrome) 주소창에 다음 주소를 입력하세요:")
        print(f"    chrome://flags/#unsafely-treat-insecure-origin-as-secure")
        print(f" 2. 해당 항목에 '{tablet_url}' 주소를 붙여넣고 [Enabled]로 변경 후 재시작하세요.")
        print(f"    (이 1번 설정으로 모든 경고 없이 카메라가 100% 즉시 작동합니다!)")
    else:
        print(f" 1. 태블릿에서 '{tablet_url}' 접속 시 '고급' -> '계속 진행'을 누르세요.")
    print("=" * 65)

    # 1. FastAPI 서버 백그라운드 스레드 실행
    server_thread = threading.Thread(target=run_uvicorn_server, args=(cert_file, key_file, port), daemon=True)
    server_thread.start()

    time.sleep(1.2)

    # 2. 관리자 인터페이스 실행 (CLI 모드 또는 GUI 창)
    try:
        if args.cli:
            from cli_app import main as cli_main
            cli_main(port=port)
        else:
            admin_gui = Life4CutAdminApp(server_url=admin_server_url)
            admin_gui.mainloop()
    except KeyboardInterrupt:
        print("\n프로그램을 종료합니다.")
    except Exception as e:
        print(f"\n[오류] 관리자 실행 중 오류 발생: {e}")

if __name__ == "__main__":
    main()
