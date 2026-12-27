import json
import websocket

# 서버 웹소켓 기본 주소
SERVER_WS_URL = "ws://127.0.0.1:8000/ws/admin"

def command(conn, user_input):
    user_input = user_input.strip()
    if not user_input:
        return None

    try:
        if user_input == "r":
            # 초기화 명령 전송
            conn.send(json.dumps({"command": "force_reset"}))
            print("✅ 태블릿을 홈 화면으로 초기화했습니다.")

        elif user_input == "s":
            # 촬영 명령 전송
            conn.send(json.dumps({"command": "force_shoot"}))
            print("✅ 원격 촬영 명령을 보냈습니다.")

        elif user_input.startswith("a "):
            # 알림 메시지 추출 후 전송 ('a ' 뒤 내용)
            msg = user_input[2:].strip()
            conn.send(json.dumps({"command": "send_alert", "message": msg}))
            print(f"✅ 태블릿으로 알림 전송: '{msg}'")

        elif user_input == "e":
            print("프로그램을 종료합니다.")
            return "breakcommand"

        elif user_input == "h":
            print("""==================================================
인생네컷 CLI 시스템
==================================================
r        = 초기화
s        = 촬영
a (내용) = 알림 전송
e        = 나가기
h        = 이 도움말 출력
저장 위치: saved_photos 폴더에 저장됩니다.
==================================================""")

        else:
            print("❌ 알 수 없는 명령어입니다. (h를 누르면 도움말 확인)")

    except Exception as e:
        print(f"❌ 명령 전송 실패: {e}")

    return None

def main(port=8000):
    print("""==================================================
인생네컷 CLI 시스템
==================================================
r        = 초기화
s        = 촬영
a (내용) = 알림 전송
e        = 나가기
h        = 이 창 출력
저장 위치: saved_photos 폴더에 저장됩니다.
==================================================""")

    # 서버 연결 (기본 8000)
    target_port = port if port else 8000
    try:
        url = f"ws://127.0.0.1:{target_port}/ws/admin"
        conn = websocket.create_connection(url)
        print(f"🟢 서버에 성공적으로 연결되었습니다! (포트: {target_port})\n")
    except Exception as e:
        print(f"❌ 서버 연결 실패 (서버가 켜져 있는지 확인하세요): {e}")
        return

    try:
        while True:
            g = input("\n Ph >> ")
            result = command(conn, g)
            if result == "breakcommand":
                break
    finally:
        conn.close()

if __name__ == "__main__":
    main()
