import os
import sys
import ssl
import json
import socket
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
from PIL import Image, ImageTk
import requests
import websocket
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = Path(__file__).resolve().parent
PHOTOS_DIR = BASE_DIR / "saved_photos"
PHOTOS_DIR.mkdir(exist_ok=True)

# OS별 기본 한글 폰트 감지 (Windows, macOS, Linux 크로스 플랫폼)
if sys.platform == "win32":
    FONT_FAMILY = "Malgun Gothic"
elif sys.platform == "darwin":
    FONT_FAMILY = "Apple SD Gothic Neo"
else:
    FONT_FAMILY = "Noto Sans CJK KR"

class Life4CutAdminApp(tk.Tk):
    def __init__(self, server_url="http://127.0.0.1:8000"):
        super().__init__()
        self.server_url = server_url
        self.ws_url = server_url.replace("http://", "ws://").replace("https://", "wss://") + "/ws/admin"
        
        self.title("인생네컷 [운영자 관리 센터]")
        self.geometry("1100x700")
        self.minsize(920, 600)
        self.configure(bg="#f8f9fa")

        self.ws = None
        self.preview_image_tk = None
        self.qr_image_tk = None
        self.current_selected_photo = None

        self.is_fullscreen = False
        self.bind("<F11>", self.toggle_fullscreen)
        self.bind("<Escape>", self.exit_fullscreen)

        self.setup_styles()
        self.build_ui()
        self.start_websocket_thread()
        self.refresh_photos_list()

    def setup_styles(self):
        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except Exception:
            pass
        
        self.style.configure("Header.TLabel", font=(FONT_FAMILY, 18, "bold"), background="#f8f9fa", foreground="#e04d73")
        self.style.configure("SubHeader.TLabel", font=(FONT_FAMILY, 11), background="#f8f9fa", foreground="#555555")
        self.style.configure("Card.TFrame", background="#ffffff", relief="flat")
        self.style.configure("Status.TLabel", font=(FONT_FAMILY, 12, "bold"), background="#ffffff", foreground="#2b8a3e")
        self.style.configure("Action.TButton", font=(FONT_FAMILY, 11, "bold"), padding=6)

    def build_ui(self):
        # 상단 헤더 영역
        header_frame = tk.Frame(self, bg="#ffffff", height=70, bd=1, relief="solid")
        header_frame.pack(fill="x", side="top", padx=10, pady=(10, 5))
        
        # 헤더 좌측 타이틀
        title_box = tk.Frame(header_frame, bg="#ffffff")
        title_box.pack(side="left", padx=16, pady=10)
        
        lbl_title = tk.Label(title_box, text="📸 인생네컷 운영자 관리 시스템", font=(FONT_FAMILY, 16, "bold"), bg="#ffffff", fg="#e04d73")
        lbl_title.pack(anchor="w")
        
        self.lbl_server_info = tk.Label(title_box, text="서버 접속 주소 확인 중...", font=(FONT_FAMILY, 10), bg="#ffffff", fg="#666666")
        self.lbl_server_info.pack(anchor="w")

        # 헤더 우측 태블릿 연결 상태 및 전체화면 버튼
        status_box = tk.Frame(header_frame, bg="#ffffff")
        status_box.pack(side="right", padx=16, pady=10)
        
        self.lbl_tablet_status = tk.Label(status_box, text="📱 태블릿: 대기 중", font=(FONT_FAMILY, 12, "bold"), bg="#fff0f3", fg="#c92a54", padx=12, pady=6, bd=1, relief="solid")
        self.lbl_tablet_status.pack(side="left")

        self.btn_fs = tk.Button(status_box, text="⛶ 전체화면 (F11)", font=(FONT_FAMILY, 9, "bold"), bg="#f1f3f5", fg="#495057", relief="groove", cursor="hand2", command=self.toggle_fullscreen)
        self.btn_fs.pack(side="left", padx=(10, 0))

        # 메인 3단 분할 레이아웃
        main_paned = tk.PanedWindow(self, orient="horizontal", bg="#e9ecef", bd=0, sashwidth=6)
        main_paned.pack(fill="both", expand=True, padx=10, pady=5)

        # -------------------------------------------------------------
        # 1구역 (좌측): 태블릿 실시간 상태 & 원격 제어 & QR코드 안내
        # -------------------------------------------------------------
        left_frame = tk.Frame(main_paned, bg="#ffffff", bd=1, relief="solid")
        main_paned.add(left_frame, minsize=300, width=320)

        lbl_panel_title = tk.Label(left_frame, text="⚙️ 태블릿 상태 및 제어", font=(FONT_FAMILY, 13, "bold"), bg="#ffffff", fg="#333333")
        lbl_panel_title.pack(anchor="w", padx=14, pady=(12, 6))

        # 현재 태블릿 상태 카드
        state_card = tk.LabelFrame(left_frame, text=" 📱 실시간 진행 상태 ", font=(FONT_FAMILY, 10, "bold"), bg="#ffffff", fg="#495057", padx=10, pady=8)
        state_card.pack(fill="x", padx=12, pady=6)

        self.lbl_current_step = tk.Label(state_card, text="대기 중 (시작 화면)", font=(FONT_FAMILY, 12, "bold"), bg="#e7f5ff", fg="#1971c2", pady=8)
        self.lbl_current_step.pack(fill="x")

        # 원격 제어 버튼 박스
        ctrl_box = tk.LabelFrame(left_frame, text=" ⚡ 원격 제어 패널 ", font=(FONT_FAMILY, 10, "bold"), bg="#ffffff", fg="#495057", padx=10, pady=10)
        ctrl_box.pack(fill="x", padx=12, pady=8)

        btn_reset = tk.Button(ctrl_box, text="🛑 태블릿 강제 초기화 (홈으로)", bg="#ff6b6b", fg="white", font=(FONT_FAMILY, 10, "bold"), relief="flat", cursor="hand2", command=self.cmd_force_reset)
        btn_reset.pack(fill="x", pady=4)

        btn_shoot = tk.Button(ctrl_box, text="📸 태블릿 원격 촬영 트리거", bg="#339af0", fg="white", font=(FONT_FAMILY, 10, "bold"), relief="flat", cursor="hand2", command=self.cmd_force_shoot)
        btn_shoot.pack(fill="x", pady=4)

        # 메시지 전송
        msg_frame = tk.Frame(ctrl_box, bg="#ffffff")
        msg_frame.pack(fill="x", pady=(8, 2))
        
        self.ent_msg = tk.Entry(msg_frame, font=(FONT_FAMILY, 10))
        self.ent_msg.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.ent_msg.insert(0, "시간이 다 되었습니다!")

        btn_send_msg = tk.Button(msg_frame, text="알림 전송", bg="#51cf66", fg="white", font=(FONT_FAMILY, 9, "bold"), relief="flat", command=self.cmd_send_alert)
        btn_send_msg.pack(side="right")

        # QR코드 접속 안내 박스
        qr_box = tk.LabelFrame(left_frame, text=" 📲 태블릿 연결 QR코드 ", font=(FONT_FAMILY, 10, "bold"), bg="#ffffff", fg="#495057", padx=8, pady=8)
        qr_box.pack(fill="both", expand=True, padx=12, pady=(4, 12))

        self.lbl_qr = tk.Label(qr_box, bg="#ffffff")
        self.lbl_qr.pack(expand=True)

        # -------------------------------------------------------------
        # 2구역 (중앙): 저장된 완성 사진 목록 (갤러리 리스트)
        # -------------------------------------------------------------
        mid_frame = tk.Frame(main_paned, bg="#ffffff", bd=1, relief="solid")
        main_paned.add(mid_frame, minsize=260, width=300)

        mid_header = tk.Frame(mid_frame, bg="#ffffff")
        mid_header.pack(fill="x", padx=10, pady=(10, 5))

        lbl_list_title = tk.Label(mid_header, text="🖼️ 완성 사진 목록", font=(FONT_FAMILY, 12, "bold"), bg="#ffffff", fg="#333333")
        lbl_list_title.pack(side="left")

        btn_refresh = tk.Button(mid_header, text="🔄 새로고침", font=(FONT_FAMILY, 9), relief="groove", command=self.refresh_photos_list)
        btn_refresh.pack(side="right")

        # 트리뷰 리스트
        cols = ("time", "cuts", "name")
        self.tree_photos = ttk.Treeview(mid_frame, columns=cols, show="headings", selectmode="browse")
        self.tree_photos.heading("time", text="촬영 시각")
        self.tree_photos.heading("cuts", text="프레임")
        self.tree_photos.heading("name", text="파일명")
        
        self.tree_photos.column("time", width=85, anchor="center")
        self.tree_photos.column("cuts", width=50, anchor="center")
        self.tree_photos.column("name", width=140, anchor="w")

        tree_scroll = ttk.Scrollbar(mid_frame, orient="vertical", command=self.tree_photos.yview)
        self.tree_photos.configure(yscrollcommand=tree_scroll.set)

        self.tree_photos.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        tree_scroll.pack(side="right", fill="y", padx=(0, 10), pady=10)

        self.tree_photos.bind("<<TreeviewSelect>>", self.on_photo_selected)

        # -------------------------------------------------------------
        # 3구역 (우측): 선택된 사진 대형 미리보기 & 즉시 인쇄/다운로드
        # -------------------------------------------------------------
        right_frame = tk.Frame(main_paned, bg="#ffffff", bd=1, relief="solid")
        main_paned.add(right_frame, minsize=400, width=480)

        lbl_preview_title = tk.Label(right_frame, text="✨ 사진 상세 뷰어", font=(FONT_FAMILY, 12, "bold"), bg="#ffffff", fg="#333333")
        lbl_preview_title.pack(anchor="w", padx=12, pady=(10, 5))

        # 사진 이미지 표시 레이블
        self.lbl_photo_preview = tk.Label(right_frame, text="좌측 목록에서 사진을 선택하세요", bg="#f1f3f5", fg="#888888", font=(FONT_FAMILY, 11))
        self.lbl_photo_preview.pack(fill="both", expand=True, padx=12, pady=8)

        # 액션 버튼 모음 (폴더 열기, 인쇄, 다른이름 저장)
        action_bar = tk.Frame(right_frame, bg="#ffffff")
        action_bar.pack(fill="x", padx=12, pady=(0, 12))

        btn_open_folder = tk.Button(action_bar, text="📁 저장 폴더 열기", bg="#f1f3f5", font=(FONT_FAMILY, 10, "bold"), relief="groove", cursor="hand2", command=self.cmd_open_photos_folder)
        btn_open_folder.pack(side="left", fill="x", expand=True, padx=2)

        btn_save_as = tk.Button(action_bar, text="💾 파일 저장", bg="#f1f3f5", font=(FONT_FAMILY, 10, "bold"), relief="groove", cursor="hand2", command=self.cmd_save_as)
        btn_save_as.pack(side="left", fill="x", expand=True, padx=2)

        btn_print = tk.Button(action_bar, text="🖨️ 즉시 인쇄", bg="#4ecdc4", fg="#ffffff", font=(FONT_FAMILY, 10, "bold"), relief="flat", cursor="hand2", command=self.cmd_print_photo)
        btn_print.pack(side="left", fill="x", expand=True, padx=2)

        self.update_server_network_info()

    def update_server_network_info(self):
        """서버 IP 및 QR코드 렌더링"""
        try:
            res = requests.get(f"{self.server_url}/api/info", timeout=3, verify=False)
            if res.status_code == 200:
                data = res.json()
                tablet_url = data.get("url", self.server_url)
                self.lbl_server_info.config(text=f"🌐 태블릿 브라우저 접속 주소: {tablet_url}")

                # QR코드 생성
                try:
                    import qrcode
                    qr = qrcode.QRCode(box_size=3, border=2)
                    qr.add_data(tablet_url)
                    qr.make(fit=True)
                    qr_img = qr.make_image(fill_color="black", back_color="white")
                    
                    self.qr_image_tk = ImageTk.PhotoImage(qr_img)
                    self.lbl_qr.config(image=self.qr_image_tk, text="")
                except Exception:
                    self.lbl_qr.config(text=f"태블릿 접속 주소:\n{tablet_url}")
        except Exception:
            self.lbl_server_info.config(text=f"🌐 서버 연결 대기 중 ({self.server_url})")

    # =========================================================
    # WebSocket 통신 (백그라운드 스레드)
    # =========================================================
    def start_websocket_thread(self):
        t = threading.Thread(target=self.run_websocket, daemon=True)
        t.start()

    def run_websocket(self):
        while True:
            try:
                self.ws = websocket.WebSocketApp(
                    self.ws_url,
                    on_message=self.on_ws_message,
                    on_error=self.on_ws_error,
                    on_close=self.on_ws_close,
                    on_open=self.on_ws_open
                )
                self.ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE, "check_hostname": False})
            except Exception:
                pass
            import time
            time.sleep(2)

    def on_ws_open(self, ws):
        self.after(0, lambda: self.lbl_tablet_status.config(text="📱 서버 연결됨", bg="#e6fcf5", fg="#0ca678"))
        self.after(0, self.update_server_network_info)

    def on_ws_close(self, ws, close_status_code, close_msg):
        self.after(0, lambda: self.lbl_tablet_status.config(text="⚠️ 서버 재연결 중", bg="#fff5f5", fg="#e03131"))

    def on_ws_error(self, ws, error):
        pass

    def on_ws_message(self, ws, message):
        try:
            data = json.loads(message)
            msg_type = data.get("type")

            if msg_type == "tablet_status":
                connected = data.get("connected", False)
                if connected:
                    self.after(0, lambda: self.lbl_tablet_status.config(text="📱 태블릿 연결됨! 🟢", bg="#e6fcf5", fg="#0ca678"))
                else:
                    self.after(0, lambda: self.lbl_tablet_status.config(text="📱 태블릿 연결 대기 🔴", bg="#fff0f3", fg="#c92a54"))

            elif msg_type == "tablet_state_change":
                step = data.get("step", "idle")
                frame_cuts = data.get("frame_type", "4")
                step_texts = {
                    "idle": "대기 중 (시작 화면)",
                    "home": "대기 중 (시작 화면)",
                    "shooting": f"📷 사진 촬영 중 ({frame_cuts}컷)",
                    "completed": "🎉 사진 완성 완료!"
                }
                txt = step_texts.get(step, step)
                self.after(0, lambda: self.lbl_current_step.config(text=txt))

            elif msg_type == "new_photo_saved":
                photo = data.get("photo")
                self.after(0, lambda: self.handle_new_photo_saved(photo))

        except Exception as e:
            print("WS Message process error:", e)

    def handle_new_photo_saved(self, photo_info):
        self.refresh_photos_list()
        filename = photo_info.get("filename")
        if filename:
            filepath = PHOTOS_DIR / filename
            self.show_photo_preview(filepath)

    # =========================================================
    # 원격 명령 전송
    # =========================================================
    def send_admin_command(self, cmd_dict):
        if self.ws and self.ws.sock and self.ws.sock.connected:
            self.ws.send(json.dumps(cmd_dict))
        else:
            messagebox.showwarning("알림", "서버와 웹소켓 연결이 되어있지 않습니다.")

    def cmd_force_reset(self):
        if messagebox.askyesno("확인", "정말로 태블릿을 시작 화면(홈)으로 강제 초기화할까요?"):
            self.send_admin_command({"command": "force_reset"})

    def cmd_force_shoot(self):
        self.send_admin_command({"command": "force_shoot"})

    def cmd_send_alert(self):
        msg = self.ent_msg.get().strip()
        if msg:
            self.send_admin_command({"command": "send_alert", "message": msg})

    # =========================================================
    # 사진 갤러리 및 미리보기
    # =========================================================
    def refresh_photos_list(self):
        for row in self.tree_photos.get_children():
            self.tree_photos.delete(row)

        files = list(PHOTOS_DIR.glob("life4cut_*.png")) + list(PHOTOS_DIR.glob("life4cut_*.jpg"))
        files.sort(key=lambda x: x.stat().st_mtime, reverse=True)

        for f in files:
            import datetime
            mtime = datetime.datetime.fromtimestamp(f.stat().st_mtime).strftime("%H:%M:%S")
            cuts = "4컷"
            if "1cut" in f.name: cuts = "1컷"
            elif "2cut" in f.name: cuts = "2컷"
            elif "8cut" in f.name: cuts = "8컷"
            
            self.tree_photos.insert("", "end", values=(mtime, cuts, f.name), tags=(str(f),))

        # 목록 첫 번째 항목 자동 선택
        children = self.tree_photos.get_children()
        if children and not self.current_selected_photo:
            self.tree_photos.selection_set(children[0])
            self.on_photo_selected(None)

    def on_photo_selected(self, event):
        selected = self.tree_photos.selection()
        if not selected: return
        item = self.tree_photos.item(selected[0])
        filename = item["values"][2]
        filepath = PHOTOS_DIR / filename
        self.show_photo_preview(filepath)

    def show_photo_preview(self, filepath: Path):
        if not filepath.exists(): return
        self.current_selected_photo = filepath

        try:
            pil_img = Image.open(filepath)
            # 미리보기 비율 맞춤 (최대 420x560)
            pil_img.thumbnail((420, 560), Image.Resampling.LANCZOS)
            self.preview_image_tk = ImageTk.PhotoImage(pil_img)
            self.lbl_photo_preview.config(image=self.preview_image_tk, text="")
        except Exception as e:
            self.lbl_photo_preview.config(text=f"이미지 로드 실패: {e}", image="")

    def cmd_open_photos_folder(self):
        """저장된 사진 폴더 열기 (Windows / macOS / Linux 호환)"""
        path_str = str(PHOTOS_DIR.resolve())
        try:
            if sys.platform == "win32":
                os.startfile(path_str)
            elif sys.platform == "darwin":
                subprocess.run(["open", path_str])
            else:
                subprocess.run(["xdg-open", path_str])
        except Exception as e:
            messagebox.showerror("오류", f"폴더 열기 실패:\n{e}")

    def cmd_save_as(self):
        """다른 이름으로 저장"""
        if not self.current_selected_photo or not self.current_selected_photo.exists():
            messagebox.showinfo("알림", "저장할 사진을 먼저 선택해주세요.")
            return

        dest = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG Image", "*.png"), ("JPEG Image", "*.jpg")],
            initialfile=self.current_selected_photo.name
        )
        if dest:
            import shutil
            shutil.copy2(self.current_selected_photo, dest)
            messagebox.showinfo("완료", "사진이 성공적으로 저장되었습니다!")

    def cmd_print_photo(self):
        """사진 인쇄 대화상자 또는 뷰어로 열기 (Windows / macOS / Linux 호환)"""
        if not self.current_selected_photo or not self.current_selected_photo.exists():
            messagebox.showinfo("알림", "인쇄할 사진을 먼저 선택해주세요.")
            return

        path_str = str(self.current_selected_photo.resolve())
        try:
            if sys.platform == "win32":
                try:
                    os.startfile(path_str, "print")
                except Exception:
                    os.startfile(path_str)
            elif sys.platform == "darwin":
                subprocess.run(["lpr", path_str])
            else:
                subprocess.run(["xdg-open", path_str])
        except Exception as e:
            messagebox.showerror("인쇄 오류", f"인쇄를 실행할 수 없습니다:\n{e}")

    # =========================================================
    # 전체화면 기능
    # =========================================================
    def toggle_fullscreen(self, event=None):
        self.is_fullscreen = not self.is_fullscreen
        self.attributes("-fullscreen", self.is_fullscreen)
        if self.is_fullscreen:
            self.btn_fs.config(text="🗗 창모드 (Esc)")
        else:
            self.btn_fs.config(text="⛶ 전체화면 (F11)")

    def exit_fullscreen(self, event=None):
        if self.is_fullscreen:
            self.toggle_fullscreen()

if __name__ == "__main__":
    app = Life4CutAdminApp()
    app.mainloop()
