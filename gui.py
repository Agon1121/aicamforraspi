"""터치스크린과 세 개의 물리 버튼으로 조작하는 촬영 화면."""
import signal
import subprocess
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from tkinter import font as tkfont

from PIL import Image, ImageTk

import artwork as art
from hardware import Board, DemoCamera, PiCamera
from station import Station


def inside(pos, box):
    return box[0] <= pos[0] <= box[2] and box[1] <= pos[1] <= box[3]


class Window:
    def __init__(self, root, station, board=None, system_power=False):
        self.root, self.station, self.board = root, station, board
        self.system_power = system_power
        root.title("CAMERA ][  |  문제 카메라")
        root.geometry("800x480")
        root.minsize(480, 288)
        self.canvas = tk.Canvas(root, highlightthickness=0, bg=art.INK)
        self.canvas.pack(fill="both", expand=True)
        self.item = self.canvas.create_image(0, 0, anchor="nw")
        self.panel = tk.Frame(root, bg=art.SCREEN)
        families = set(tkfont.families(root))
        self.family = next((f for f in ("Noto Sans CJK KR", "NanumGothic", "Malgun Gothic")
                            if f in families), "TkDefaultFont")
        self.terminal = next((x for x in ("Consolas","DejaVu Sans Mono") if x in families),self.family)
        self.body = tk.Text(self.panel, wrap="char", relief="flat", highlightthickness=0,
                            bg=art.SCREEN, fg=art.PHOSPHOR, padx=13, pady=14, spacing2=4)
        bar = tk.Frame(self.panel,bg=art.SCREEN)
        for key,direction in [("^",-1),("v",1)]:
            tk.Button(bar,text=key,command=lambda n=direction:self.body.yview_scroll(n*4,"units"),
                      bg="#203e29",fg=art.PHOSPHOR,bd=0,width=3,font=(self.terminal,14)).pack(expand=True,fill="both")
        bar.pack(side="right", fill="y")
        self.body.pack(expand=True, fill="both")
        self.body.bind("<Button-1>", lambda e: self.body.scan_mark(e.x, e.y))
        self.body.bind("<B1-Motion>", lambda e: self.body.scan_dragto(e.x, e.y))
        self.size = (800, 480)
        self.origin = (0, 0)
        self.key = self.last = self.pressed = self.hold = None
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        root.bind("<Escape>", lambda e: station.reset("quit"))
        root.bind("<space>", lambda e: self.dispatch("capture"))
        root.bind("<Return>", lambda e: station.action("send"))
        root.protocol("WM_DELETE_WINDOW", lambda: station.reset("quit"))
        if station.files:
            self.picker = tk.Frame(root, bg=art.SCREEN)
            self.thumb = tk.Label(self.picker, bg=art.SCREEN, fg=art.PHOSPHOR, font=(self.family,12), text="파일 추가를 눌러 문제 사진을 선택하세요.")
            self.thumb.pack(fill="both",expand=True)
            controls = tk.Frame(self.picker, bg=art.SCREEN)
            controls.pack(side="bottom",fill="x")
            for name, shift in [("위로",-1),("아래로",1),("목록에서 빼기",0)]:
                tk.Button(controls,text=name,bg="#203e29",fg=art.PHOSPHOR,bd=1,pady=5,activebackground=art.PHOSPHOR,command=lambda d=shift:self.move(d)).pack(side="left",fill="x",expand=True)
            self.pages = tk.Listbox(self.picker, height=4,exportselection=False,bd=0,highlightthickness=0, bg=art.SCREEN, fg=art.PHOSPHOR, selectbackground=art.PHOSPHOR, selectforeground=art.SCREEN, font=(self.terminal,12))
            self.pages.pack(side="bottom",fill="x")
            self.pages.bind("<<ListboxSelect>>",lambda e:self.thumbnail())

    def dispatch(self,key):
        s = self.station
        if key != "capture" or not s.files:
            s.action(key)
        elif s.state == "preview":
            files = filedialog.askopenfilenames(parent=self.root,title="문제 사진 선택",
                filetypes=[("이미지","*.jpg *.jpeg *.png *.webp *.bmp *.tiff *.tif")])
            if files and s.state == "preview":
                start = len(s.session.shots)
                s.session.shots.extend(map(Path,files))
                self.refresh(start)

    def refresh(self,index):
        self.pages.delete(0,"end")
        shots = self.station.session.shots
        for n,path in enumerate(shots,1):
            self.pages.insert("end",f"{n}.  {path.name}")
        if shots:
            index = min(index,len(shots)-1)
            self.pages.selection_set(index)
            self.pages.see(index)
        self.thumbnail()

    def thumbnail(self):
        from preprocess import _read
        self.photo_file = None
        self.thumb.configure(image="",text="파일 추가를 눌러 문제 사진을 선택하세요.")
        if self.pages.curselection() and self.station.state == "preview":
            try:
                with _read(self.station.session.shots[self.pages.curselection()[0]]) as im:
                    im.thumbnail((440,215))
                    self.photo_file = ImageTk.PhotoImage(im)
                self.thumb.configure(image=self.photo_file,text="")
            except (ValueError,OSError,Image.DecompressionBombError):
                self.thumb.configure(text="이미지를 읽지 못했습니다. 목록에서 빼 주세요.")

    def move(self,shift):
        if self.station.state != "preview" or not self.pages.curselection():
            return
        i = self.pages.curselection()[0]
        shots = self.station.session.shots
        if shift == 0:
            shots.pop(i)
        elif 0 <= i+shift < len(shots):
            shots.insert(i+shift,shots.pop(i))
        else:
            return
        self.refresh(i+shift)

    def hit(self, e):
        x = (e.x - self.origin[0]) * 800 / self.size[0]
        y = (e.y - self.origin[1]) * 480 / self.size[1]
        for name, box in [("power",art.POWER), ("capture",art.CAPTURE), ("send",art.SEND)]:
            if inside((x,y),box):
                return name

    def press(self, event):
        self.pressed = self.hit(event)
        if self.pressed == "power":
            self.hold = time.monotonic()

    def release(self, event):
        if self.pressed and self.pressed == self.hit(event):
            key = self.pressed
            if key == "power":
                key = "power" if time.monotonic() - self.hold >= 3 else "restart"
            self.dispatch(key)
        self.hold = self.pressed = None

    def show_text(self, text, scale):
        self.body.configure(state="normal")
        self.body.delete("1.0", "end")
        if text:
            self.body.insert("end", text)
            self.body.yview_moveto(0)
            self.body.configure(font=(self.terminal, -round(19*scale)))
            self.panel.place(x=self.origin[0]+round(36*scale), y=self.origin[1]+round(91*scale),
                             width=round(468*scale), height=round(351*scale))
        else:
            self.panel.place_forget()
        self.body.configure(state="disabled")

    def paint(self, now, signals):
        s = self.station
        w,h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if min(w,h) < 2:
            return
        scale = min(w/800,h/480)
        self.size = round(800*scale), round(480*scale)
        self.origin = (w-self.size[0])//2, (h-self.size[1])//2
        key = (s.state, len(s.session.shots), s.demo, s.status, *signals[:2])
        busy = s.state in ("processing", "cleaning") or (s.state == "preview" and not s.files and s.preview is None)
        step = int(now*9) if busy else 0
        text = s.text
        rows = s.session.profile.rows
        if text and rows and s.state in ("result","error"):
            text = s.session.profile.summary()+"\n\n"+text
        stamp = (key, w, h, step, id(s.preview), text)
        if self.last == stamp:
            return
        if self.last is None or self.last[-1] != text or self.last[1:3] != (w,h):
            self.show_text(text, scale)
        if self.key != key:
            self.base = art.skin(*key,files=s.files)
            self.key = key
        if s.files:
            if s.state == "preview":
                self.picker.place(x=self.origin[0]+round(36*scale),y=self.origin[1]+round(91*scale),
                                  width=round(468*scale),height=round(351*scale))
            else:
                self.picker.place_forget()
                self.pages.delete(0,"end")
                self.thumb.configure(image="")
                self.photo_file = None
        runtime = now-s.started if s.state=="processing" else s.elapsed
        frame = art.frame(self.base, s.preview, step, s.state if busy else False,
                          runtime, s.state=="off", rows[-1].line() if rows and s.state=="processing" else "")
        if self.size != frame.size:
            frame = frame.resize(self.size, Image.Resampling.BILINEAR)
        if getattr(self,"photo",None) is None or self.photo.width()!=self.size[0] or self.photo.height()!=self.size[1]:
            self.photo = ImageTk.PhotoImage(frame, master=self.root)
            self.canvas.itemconfigure(self.item, image=self.photo)
        else:
            self.photo.paste(frame)
        self.canvas.coords(self.item, *self.origin)
        self.last = stamp

    def tick(self):
        s, now = self.station, time.monotonic()
        if self.hold is not None and now - self.hold >= 3:
            self.hold = self.pressed = None
            s.action("power")
        if self.board:
            for key in self.board.poll(now):
                s.action(key, self.system_power)
        s.tick()
        if s.state in ("poweroff","reboot"):
            try:
                subprocess.run(["systemctl", "--no-ask-password", s.state], check=True, timeout=10)
                s.state = "quit"
            except (OSError, subprocess.SubprocessError) as exc:
                s.state, s.text = "error", f"전원 제어 실패\n{exc}"
                s.feedback.error = True
        if s.state == "quit":
            self.root.quit()
            return
        signals = (False,False,False) if s.state=="off" else s.feedback.signals(now,s.state=="capturing")
        if self.board:
            self.board.write(signals)
        self.paint(now,signals)
        self.root.after(20,self.tick)


def run(args):
    root = tk.Tk()
    root.attributes("-fullscreen", args.fullscreen)
    board = None
    station = Station(None if args.files else DemoCamera() if args.demo else PiCamera(), demo=args.demo, models=args.models)
    try:
        if args.gpio:
            board = Board(args.power_pin)
        window = Window(root, station, board, args.system_power)
        def fail(kind, value, traceback):
            sys.excepthook(kind, value, traceback)
            root.quit()
        root.report_callback_exception = fail
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: station.reset("quit"))
        root.after(10, window.tick)
        root.mainloop()
    finally:
        try:
            if board:
                board.close()
        finally:
            station.close()
            root.destroy()
