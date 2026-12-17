"""Apple II 스타일의 800×480 제어판과 녹색 모니터."""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

INK, SCREEN, PHOSPHOR = "#292720", "#091b12", "#99ff9f"
WHITE = "#f7f3df"
DIM, EDGE, CASE = "#69bd78", "#655f51", "#d6ccb1"
VIEW = (36,91,504,442)
POWER = (702, 23, 778, 75)
CAPTURE = (539, 304, 778, 369)
SEND = (539, 381, 778, 447)


@lru_cache(maxsize=24)
def mono(size):
    for path in ("C:/Windows/Fonts/consolab.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
                 "/usr/share/fonts/truetype/liberation2/LiberationMono-Bold.ttf"):
        if Path(path).is_file():
            return ImageFont.truetype(path,size)
    return font(size)


def label(d,x,y,text,size,color=PHOSPHOR,anchor="lm"):
    face = mono(size) if text.isascii() else font(size)
    d.text((x,y),text,font=face,fill=color,anchor=anchor)


def keycap(d,rect,title,legend,active=True,accent=False):
    x,y,r,b = rect
    face = ("#c16a39" if accent else "#524d43") if active else "#afa68e"
    ink = WHITE if active else "#655e4e"
    d.rounded_rectangle((x,y,r,b+2),6,"#8b806b")
    d.rounded_rectangle(rect,6,INK)
    d.rounded_rectangle((x+3,y+3,r-3,b-3),5,"#723f27" if accent else "#39362e")
    d.rounded_rectangle((x+6,y+3,r-6,b-10),4,face)
    d.line((x+10,y+5,r-10,y+5),"#df986f" if accent else "#958e79")
    if legend:
        label(d,x+18,y+27,title,21,ink)
        label(d,r-17,y+27,legend,15,ink,"rm")
    else:
        label(d,(x+r)//2,y+22,title,16,ink,"mm")


def skin(state, count, demo, status, red=True, green=False, files=False):
    im = Image.new("RGB", (800,480), CASE)
    d = ImageDraw.Draw(im)
    d.rectangle((0,0,799,479), outline="#988e78",width=3)
    d.line((4,4,795,4),"#f8efd5",3)
    d.line((4,473,795,473),"#b5aa90",5)
    # 모니터의 안쪽 경사면과 고무 테두리
    for box,r,color in [((13,14,526,466),25,"#f5edd4"),((13,12,526,463),25,"#938977"),
                        ((17,16,522,459),22,"#4a463c"),((22,21,517,454),20,"#151811"),
                        ((28,27,511,448),15,SCREEN)]:
        d.rounded_rectangle(box,r,color)
    for n,col in enumerate(("#589c42","#f1b22a","#e58034","#d54b46","#9e508d","#4b87ad")):
        d.rectangle((542,26+5*n,571,30+5*n),col)
    label(d,580,43,"CAMERA ][",21,INK)
    label(d,542,70,"PERSONAL  SYSTEM",13,EDGE)
    keycap(d,POWER,"POWER","")
    for n in range(13):
        x = 542 + n*18
        d.rounded_rectangle((x,91,x+12,124),3,"#f5edd4")
        d.rounded_rectangle((x,90,x+12,122),3,"#8b826e")
        d.rounded_rectangle((x+2,90,x+10,119),2,"#464238")
    d.rounded_rectangle((539,145,778,252),8,EDGE)
    d.rounded_rectangle((542,148,775,249),6,SCREEN)
    for y in range(150,247,4):
        d.line((546,y,771,y),"#10261a")
    if state != "off":
        label(d,558,173,"FILES" if files else "SHOTS",17,DIM)
        label(d,758,172,f"{count:03d}",26,PHOSPHOR,"rm")
        d.line((557,192,758,192),"#34583c")
        label(d,558,220,"TIME",17,DIM)
        mode = "DEMO" if demo else "FILE" if files else "CAM"
        title = {"result":"SOLUTION","error":"ERROR","processing":"RUN","cleaning":"RESET",
                 "capturing":"CAPTURE"}.get(state,"READY")
        label(d,43,57,"] "+title,23)
        d.rectangle((46+len("] "+title)*13,48,56+len("] "+title)*13,65),PHOSPHOR)
        d.rectangle((414,44,493,68),PHOSPHOR)
        label(d,454,56,mode,18,SCREEN,"mm")
        d.line((43,79,495,79),DIM)
    for x,on,col,text in [(553,red,"#ff5c3e","POWER"),(674,green,"#71fa83","SHOT")]:
        d.ellipse((x-9,267,x+9,285),INK)
        d.ellipse((x-6,270,x+6,282),col if on else "#736e60")
        label(d,x+17,277,text,15,INK)
    ready = state=="preview"
    keycap(d,CAPTURE,"파일 추가" if files else "촬영","SPACE",ready)
    active = state in ("result","error","processing") or (ready and count>0)
    keycap(d,SEND,{"processing":"취소","result":"처음으로","error":"처음으로",
                  "cleaning":"정리 중"}.get(state,"전송"),"RETURN",active,active)
    if state in ("processing","cleaning") or (ready and not files):
        label(d,270,224,status,23,PHOSPHOR,"mm")
    return im


def frame(base, preview=None, step=0, busy=False, runtime=None, off=False, usage=""):
    im = base.copy()
    d = ImageDraw.Draw(im)
    if not off:
        label(d,758,219,"--.-- s" if runtime is None else f"{runtime:.2f} s",21,PHOSPHOR,"rm")
    if preview is not None:
        view = ImageOps.contain(preview,(468,351))
        im.paste(view,(270-view.width//2,267-view.height//2))
        for x,dx in [(47,1),(492,-1)]:
            for y,dy in [(102,1),(430,-1)]:
                points=[(x+dx*19,y),(x,y),(x,y+dy*19)]
                d.line(points,SCREEN,5)
                d.line(points,PHOSPHOR,2)
    elif busy:
        if usage:
            label(d,270,172,usage,17,DIM,"mm")
        for i in range(22):
            x=117+i*14
            d.rectangle((x,264,x+9,279),PHOSPHOR if (step-i)%22<5 else "#20452e")
        label(d,270,320,"[ RETURN ]  CANCEL" if busy=="processing" else "PLEASE WAIT",16,DIM,"mm")
    return im


@lru_cache(maxsize=32)
def font(size, bold=True):
    style = "Bold" if bold else "Regular"
    for path, index in [
        (f"/usr/share/fonts/opentype/noto/NotoSansCJK-{style}.ttc", 1),
        (f"/usr/share/fonts/truetype/nanum/NanumGothic{style if bold else ''}.ttf", 0),
        ("C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf", 0),
    ]:
        if Path(path).is_file():
            return ImageFont.truetype(path, size, index=index)
    raise RuntimeError("한글 글꼴이 필요합니다. fonts-noto-cjk 또는 fonts-nanum을 설치하세요.")


@lru_cache(maxsize=1)
def example():
    page = Image.new("RGB", (936, 702), "#d2c9b3")
    d = ImageDraw.Draw(page)
    d.rectangle((60, 37, 896, 685), "#958c79")
    d.rectangle((49, 26, 885, 674), "#fffcf5")
    d.text((103, 107), "수학    /    이차방정식", font=font(29), fill="#655f56")
    d.line((103, 166, 822, 166), fill=INK, width=3)
    d.text((103, 215), "1. 다음 이차방정식의 두 근의 합을", font=font(39), fill=INK)
    d.text((150, 279), "구하시오.", font=font(39), fill=INK)
    d.rectangle((145, 388, 790, 523), outline=INK, width=3)
    d.text((468, 447), "x² - 5x + 6 = 0", font=font(54), anchor="mm", fill=INK)
    return page
