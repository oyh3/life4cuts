import os
import io
import json
import base64
import socket
import datetime
from pathlib import Path
from typing import List, Dict, Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
PHOTOS_DIR = BASE_DIR / "saved_photos"
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

PHOTOS_DIR.mkdir(exist_ok=True)
STATIC_DIR.mkdir(exist_ok=True)
TEMPLATES_DIR.mkdir(exist_ok=True)

app = FastAPI(title="인생네컷 서버")

# 외부 접속(ngrok, 터널, 공인 IP 등) 및 폰트 CORS 차단 방지 미들웨어
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/saved_photos", StaticFiles(directory=str(PHOTOS_DIR)), name="saved_photos")

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

def get_local_ip():
    """노트북의 로컬 Wi-Fi / LAN IP 주소 감지 (Windows & Linux 호환)"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        # 외부 DNS 라우팅 핑을 통해 주 네트워크 인터페이스 IP 획득
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass

    try:
        hostname = socket.gethostname()
        for ip in socket.gethostbyname_ex(hostname)[2]:
            if not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
    except Exception:
        pass

    return "127.0.0.1"

class ConnectionManager:
    def __init__(self):
        self.tablet_connections: List[WebSocket] = []
        self.admin_connections: List[WebSocket] = []
        self.current_state = {
            "step": "idle", # idle, shooting, filter, decorate, completed
            "frame_type": "4", # 1, 2, 4, 8
            "tablet_connected": False,
            "last_cctv_frame": None,
            "last_saved_photo": None
        }

    async def connect_tablet(self, websocket: WebSocket):
        await websocket.accept()
        self.tablet_connections.append(websocket)
        self.current_state["tablet_connected"] = True
        await self.broadcast_to_admins({
            "type": "tablet_status",
            "connected": True,
            "state": self.current_state
        })

    def disconnect_tablet(self, websocket: WebSocket):
        if websocket in self.tablet_connections:
            self.tablet_connections.remove(websocket)
        self.current_state["tablet_connected"] = len(self.tablet_connections) > 0
        # 비동기 알림은 별도로 실행

    async def connect_admin(self, websocket: WebSocket):
        await websocket.accept()
        self.admin_connections.append(websocket)
        # 접속 즉시 현재 상태 전송
        await websocket.send_json({
            "type": "init_state",
            "state": self.current_state,
            "photos": get_saved_photos_list()
        })

    def disconnect_admin(self, websocket: WebSocket):
        if websocket in self.admin_connections:
            self.admin_connections.remove(websocket)

    async def broadcast_to_admins(self, message: dict):
        for connection in list(self.admin_connections):
            try:
                await connection.send_json(message)
            except Exception:
                if connection in self.admin_connections:
                    self.admin_connections.remove(connection)

    async def broadcast_to_tablets(self, message: dict):
        for connection in list(self.tablet_connections):
            try:
                await connection.send_json(message)
            except Exception:
                if connection in self.tablet_connections:
                    self.tablet_connections.remove(connection)

manager = ConnectionManager()

def get_saved_photos_list():
    """저장된 사진 목록 반환 (최신순)"""
    files = list(PHOTOS_DIR.glob("life4cut_*.png")) + list(PHOTOS_DIR.glob("life4cut_*.jpg"))
    files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return [
        {
            "filename": f.name,
            "url": f"/saved_photos/{f.name}",
            "created_at": datetime.datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "size_kb": round(f.stat().st_size / 1024, 1)
        }
        for f in files
    ]

SERVER_PROTOCOL = "http"
SERVER_PORT = 8000

def update_server_protocol(proto: str):
    global SERVER_PROTOCOL
    SERVER_PROTOCOL = proto

def update_server_port(port: int):
    global SERVER_PORT
    SERVER_PORT = port

@app.get("/", response_class=HTMLResponse)
async def tablet_view(request: Request):
    """태블릿 이용자용 메인 화면"""
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"local_ip": get_local_ip()}
    )

@app.get("/api/info")
async def get_system_info():
    """서버 정보 및 IP 반환"""
    ip = get_local_ip()
    return {
        "title": "인생네컷 포토부스",
        "ip": ip,
        "port": SERVER_PORT,
        "protocol": SERVER_PROTOCOL,
        "url": f"{SERVER_PROTOCOL}://{ip}:{SERVER_PORT}",
        "photos_count": len(list(PHOTOS_DIR.glob("life4cut_*.*")))
    }

@app.get("/api/photos")
async def get_photos():
    """저장된 사진 목록"""
    return get_saved_photos_list()

@app.post("/api/save-photo")
async def save_final_photo(data: Dict[str, Any]):
    """완성된 인생네컷 사진을 서버에 저장하고 관리자 PC에 알림"""
    try:
        image_b64 = data.get("image_data", "")
        frame_type = data.get("frame_type", "4")
        filter_type = data.get("filter_type", "original")
        
        if image_b64.startswith("data:image"):
            header, image_b64 = image_b64.split(",", 1)
        
        raw_bytes = base64.b64decode(image_b64)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"life4cut_{timestamp}_{frame_type}cut.png"
        filepath = PHOTOS_DIR / filename
        
        with open(filepath, "wb") as f:
            f.write(raw_bytes)
        
        photo_info = {
            "filename": filename,
            "url": f"/saved_photos/{filename}",
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "size_kb": round(len(raw_bytes) / 1024, 1),
            "frame_type": frame_type,
            "filter_type": filter_type
        }
        
        manager.current_state["last_saved_photo"] = photo_info
        manager.current_state["step"] = "completed"
        
        # 관리자 PC로 새 사진 완성 브로드캐스트
        await manager.broadcast_to_admins({
            "type": "new_photo_saved",
            "photo": photo_info,
            "total_count": len(list(PHOTOS_DIR.glob("life4cut_*.*")))
        })
        
        return {"success": True, "photo": photo_info}
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})

@app.websocket("/ws/tablet")
async def tablet_websocket(websocket: WebSocket):
    """태블릿 실시간 통신 (상태 동기화 및 원격 제어)"""
    await manager.connect_tablet(websocket)
    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")
            
            if msg_type == "state_change":
                # 태블릿 단계 변경 (홈, 촬영, 필터, 꾸미기, 완성)
                new_step = data.get("step")
                frame_type = data.get("frame_type", manager.current_state["frame_type"])
                manager.current_state["step"] = new_step
                manager.current_state["frame_type"] = frame_type
                
                await manager.broadcast_to_admins({
                    "type": "tablet_state_change",
                    "step": new_step,
                    "frame_type": frame_type
                })
                
    except WebSocketDisconnect:
        manager.disconnect_tablet(websocket)
        await manager.broadcast_to_admins({
            "type": "tablet_status",
            "connected": len(manager.tablet_connections) > 0,
            "state": manager.current_state
        })
    except Exception:
        manager.disconnect_tablet(websocket)

@app.websocket("/ws/admin")
async def admin_websocket(websocket: WebSocket):
    """관리자 PC 실시간 통신 (원격 제어 사진 실시간 수신)"""
    await manager.connect_admin(websocket)
    try:
        while True:
            data = await websocket.receive_json()
            command = data.get("command")
            
            if command == "force_reset":
                # 태블릿을 홈 화면으로 강제 초기화
                manager.current_state["step"] = "idle"
                await manager.broadcast_to_tablets({
                    "type": "remote_command",
                    "command": "reset_to_home"
                })
                await manager.broadcast_to_admins({
                    "type": "action_ack",
                    "message": "태블릿이 홈 화면으로 초기화되었습니다."
                })
            
            elif command == "force_shoot":
                # 원격 촬영 트리거
                await manager.broadcast_to_tablets({
                    "type": "remote_command",
                    "command": "trigger_shoot"
                })
            
            elif command == "send_alert":
                # 태블릿 화면에 관리자 메시지 팝업 띄우기
                msg = data.get("message", "")
                await manager.broadcast_to_tablets({
                    "type": "remote_command",
                    "command": "show_alert",
                    "message": msg
                })

    except WebSocketDisconnect:
        manager.disconnect_admin(websocket)
    except Exception:
        manager.disconnect_admin(websocket)

