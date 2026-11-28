"""台本(script.json)から、アニメーション付きの縦型動画を描画するエンジン。"""
import math, os, random, subprocess, glob
from functools import lru_cache
from multiprocessing import Pool
from PIL import Image, ImageDraw, ImageFont

W, H, S, FPS = 1080, 1920, 2, 30
BG1 = (10, 30, 52); BG2 = (22, 56, 86); BG = (16, 42, 66)
RED = (226, 52, 64); DRED = (168, 28, 44); TEAL = (64, 184, 205); DTEAL = (28, 108, 140)
ACC = (255, 110, 100); WHITE = (255, 255, 255); SUB = (165, 195, 215); GOOD = (90, 220, 140)


def clamp(x, a=0, b=1): return max(a, min(b, x))
def lerp(a, b, t): return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(len(a)))
def eob(x):
    x = clamp(x); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2
def eio(x):
    x = clamp(x); return x * x * (3 - 2 * x)


def find_font():
    cands = [os.environ.get("REEL_FONT")]
    cands += ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"]
    cands += glob.glob("/usr/share/fonts/**/NotoSansCJK*.*", recursive=True)
    for c in cands:
        if c and os.path.exists(c):
            return c
    raise RuntimeError("日本語フォントが見つかりません(fonts-noto-cjk を入れてください)")


FONT = None
@lru_cache(None)
def F(sz):
    global FONT
    if FONT is None:
        FONT = find_font()
    try:
        return ImageFont.truetype(FONT, int(sz), index=0)
    except Exception:
        return ImageFont.truetype(FONT, int(sz))


_grad = None
def grad():
    global _grad
    if _grad is None:
        g = Image.new("RGB", (1, H * S))
        for y in range(H * S):
            g.putpixel((0, y), lerp(BG1, BG2, y / (H * S)))
        _grad = g.resize((W * S, H * S))
    return _grad


def wrap(txt, size, maxw):
    f = F(size * S); out = []
    for para in str(txt).split("\n"):
        cur = ""
        for ch in para:
            if f.getlength(cur + ch) / S > maxw and cur:
                out.append(cur); cur = ch
            else:
                cur += ch
        out.append(cur)
    return "\n".join(out)


def fit(txt, size, maxw=900, maxlines=3):
    while True:
        w = wrap(txt, size, maxw)
        if w.count("\n") + 1 <= maxlines or size <= 34:
            return w, size
        size -= 4


class P:
    def __init__(s):
        s.im = grad().copy(); s.d = ImageDraw.Draw(s.im)
    def E(s, x, y, rx, ry, fill, outline=None, w=0):
        s.d.ellipse([(x - rx) * S, (y - ry) * S, (x + rx) * S, (y + ry) * S], fill=fill, outline=outline, width=int(w * S))
    def R(s, x0, y0, x1, y1, rad, fill):
        s.d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=rad * S, fill=fill)
    def PG(s, pts, fill):
        s.d.polygon([(x * S, y * S) for x, y in pts], fill=fill)
    def LN(s, pts, fill, w):
        s.d.line([(x * S, y * S) for x, y in pts], fill=fill, width=int(w * S))
    def T(s, txt, x, y, size, fill=WHITE, a=1, sc=1, sp=22, anchor="mm"):
        if a <= 0 or sc <= 0:
            return
        f = F(size * sc * S); fill = lerp(BG, fill, clamp(a))
        s.d.multiline_text((x * S, y * S), txt, font=f, fill=fill, anchor=anchor,
                           align="center", spacing=sp * sc * S)
    def cell(s, x, y, r, col=RED, dk=DRED, a=1, sq=.88, wob=0):
        if a <= 0 or r <= 1:
            return
        c = lerp(BG, col, clamp(a)); d = lerp(BG, dk, clamp(a))
        rx = r * (1 + .07 * wob); ry = r * sq * (1 - .07 * wob)
        s.E(x, y, rx, ry, c); s.E(x, y, rx * .55, ry * .55, d)
        s.E(x - rx * .32, y - ry * .38, rx * .17, ry * .1, lerp(c, WHITE, .35))


def pop(p, txt, x, y, size, t, t0, fill=WHITE, maxw=900, maxlines=3):
    k = t - t0
    if k <= 0:
        return
    txt, size = fit(txt, size, maxw, maxlines)
    p.T(txt, x, y, size, fill, a=clamp(k / .2), sc=.2 + .8 * eob(k / .5))


def bg_cells(p, t, seed, n=14, alpha=.3):
    rnd = random.Random(seed)
    for i in range(n):
        bx = rnd.uniform(60, 1020); by = rnd.uniform(200, 1500)
        r = rnd.uniform(30, 66); sp = rnd.uniform(14, 36)
        y = (by - t * sp) % 1700 + 100
        col, dk = (RED, DRED) if i % 3 else (TEAL, DTEAL)
        p.cell(bx + math.sin(t * .8 + i) * 20, y, r, col, dk, a=alpha, wob=math.sin(t * 2 + i))


# ---------------- scene renderers: f(p, t, D, sc, seed) ----------------
def sc_hook(p, t, D, sc, seed):
    bg_cells(p, t, seed, 18, .35)
    pop(p, sc["text"], 540, 760, 100, t, .3, maxw=880, maxlines=3)
    if sc.get("sub"):
        p.T(wrap(sc["sub"], 50, 900), 540, 1180, 50, SUB, a=clamp((t - 2) / .6))


def sc_bignum(p, t, D, sc, seed):
    bg_cells(p, t, seed, 8, .18)
    if sc.get("title"):
        pop(p, sc["title"], 540, 330, 70, t, .1)
    p.T(wrap(sc["label"], 54, 900), 540, 600, 54, SUB, a=clamp((t - .5) / .4))
    num = sc["number"]; dur = min(2.0, max(1.0, D * .35))
    k = eio((t - .9) / dur) if t >= .9 else 0
    v = num * k
    fmt = (lambda x: f"{x:,.1f}") if isinstance(num, float) else (lambda x: f"{int(x):,}")
    size = 150
    while F(size * S).getlength(fmt(num)) / S > 700 and size > 70:
        size -= 6
    a = clamp((t - .9) / .3)
    txt = fmt(v); fw = F(size * S).getlength(fmt(num)) / S
    pre, unit = sc.get("prefix", ""), sc.get("unit", "")
    p.T(txt, 540, 900, size, ACC, a=a)
    if pre:
        p.T(pre, 540 - fw / 2 - 55, 915, 60, SUB, a=a)
    if unit:
        p.T(unit, 540 + fw / 2 + 60, 925, 64, WHITE, a=a)
    if sc.get("caption"):
        p.T(wrap(sc["caption"], 50, 900), 540, 1200, 50, WHITE, a=clamp((t - D * .45) / .5))


def sc_steps(p, t, D, sc, seed):
    bg_cells(p, t, seed, 8, .15)
    pop(p, sc["title"], 540, 330, 70, t, .1)
    items = sc["items"][:5]; n = len(items); y0 = 600; gap = 190 if n <= 4 else 165
    span = max(1.5, D * .75)
    for i, it in enumerate(items):
        ti = .7 + i * (span / n); k = t - ti; cy = y0 + i * gap
        if i > 0 and k > 0:
            p.LN([(170, cy - gap + 48), (170, cy - 48)], lerp(BG, SUB, clamp(k / .3)), 6)
        if k <= 0:
            continue
        e = eob(k / .5); dx = (1 - e) * 400; a = clamp(k / .25)
        p.R(80 + dx, cy - 62, 1000 + dx, cy + 62, 34, lerp(BG, (30, 66, 96), a))
        p.E(170 + dx, cy, 44, 44, lerp(BG, ACC, a)); p.T(str(i + 1), 170 + dx, cy, 50, WHITE, a=a)
        w, sz = fit(it, 52, 640, 2); p.T(w, 620 + dx, cy, sz, WHITE, a=a, sp=10)


def sc_compare(p, t, D, sc, seed):
    bg_cells(p, t, seed, 8, .15)
    pop(p, sc["title"], 540, 330, 66, t, .1)
    L, R = sc["left"], sc["right"]; mx = max(L["value"], R["value"]) or 1; unit = sc.get("unit", "")
    for j, (row, col, y) in enumerate([(L, TEAL, 720), (R, ACC, 1060)]):
        k = t - (.6 + j * 1.0)
        if k <= 0:
            continue
        a = clamp(k / .3); frac = row["value"] / mx * eio(k / 1.2)
        p.T(row["label"], 540, y - 80, 56, WHITE, a=a)
        p.R(120, y - 30, 960, y + 30, 30, lerp(BG, (40, 72, 100), a))
        if frac > .02:
            p.R(120, y - 30, 120 + 840 * frac, y + 30, 30, lerp(BG, col, a))
        v = row["value"] * eio(k / 1.2)
        vs = f"{v:,.1f}" if isinstance(row["value"], float) else f"{int(v):,}"
        p.T(f"{vs}{unit}", 540, y + 85, 64, col, a=a)
        if row.get("note"):
            p.T(wrap(row["note"], 40, 900), 540, y + 160, 40, SUB, a=clamp((k - .8) / .4))


def sc_timeline(p, t, D, sc, seed):
    bg_cells(p, t, seed, 8, .15)
    pop(p, sc["title"], 540, 330, 70, t, .1)
    pr = eio((t - .8) / max(2.5, D * .65)); y = 900
    p.T(sc.get("start", "0"), 150, y + 70, 44, SUB); p.T(sc.get("end", ""), 930, y + 70, 44, SUB)
    p.R(150, y - 18, 930, y + 18, 18, (40, 72, 100))
    if pr > .01:
        p.R(150, y - 18, 150 + 780 * pr, y + 18, 18, ACC)
    p.cell(150 + 780 * pr, y, 38, wob=math.sin(t * 4))
    if sc.get("total"):
        p.T(f"{int(sc['total'] * pr):,}{sc.get('unit', '')}", 540, y - 170, 110, WHITE, a=clamp((t - .5) / .3))
    if sc.get("label"):
        p.T(wrap(sc["label"], 54, 900), 540, y + 250, 54, ACC, a=clamp((t - D * .5) / .5))


def bookmark(p, cx, cy, s, a):
    p.PG([(cx - 70 * s, cy - 90 * s), (cx + 70 * s, cy - 90 * s), (cx + 70 * s, cy + 90 * s),
          (cx, cy + 30 * s), (cx - 70 * s, cy + 90 * s)], lerp(BG, ACC, clamp(a)))


def sc_cta(p, t, D, sc, seed):
    bg_cells(p, t, seed, 10, .2)
    bookmark(p, 540, 700, 1 + .05 * math.sin(t * 7), (t - .2) / .3)
    pop(p, sc["text"], 540, 980, 80, t, .4, maxw=880)
    if sc.get("sub"):
        p.T(wrap(sc["sub"], 48, 900), 540, 1300, 48, SUB, a=clamp((t - 2) / .5))


SCENES = {"hook": sc_hook, "bignum": sc_bignum, "steps": sc_steps,
          "compare": sc_compare, "timeline": sc_timeline, "cta": sc_cta}



# =====================================================================
#  高品質版の追加部分: カメラ・細胞の部品・字幕・新しいシーン(engulf/signal/graph/multiply)
# =====================================================================
TISSUE = (38, 22, 48)

class PC(P):
    """カメラ付きのキャンバス。E/R/PG/LN は世界座標(カメラで拡大・移動)、T は画面固定(HUD)。"""
    def __init__(s):
        super().__init__(); s.z = 1.0; s.cx = 540; s.cy = 860; s.ox = 0; s.oy = 0
    def tf(s, x, y): return (s.cx + (x - s.cx) * s.z + s.ox, s.cy + (y - s.cy) * s.z + s.oy)
    def E(s, x, y, rx, ry, fill, outline=None, w=0):
        x, y = s.tf(x, y); super().E(x, y, rx * s.z, ry * s.z, fill, outline, w * s.z)
    def R(s, x0, y0, x1, y1, rad, fill):
        a = s.tf(x0, y0); b = s.tf(x1, y1); super().R(a[0], a[1], b[0], b[1], rad * s.z, fill)
    def PG(s, pts, fill): super().PG([s.tf(x, y) for x, y in pts], fill)
    def LN(s, pts, fill, w): super().LN([s.tf(x, y) for x, y in pts], fill, w * s.z)
    def TW(s, txt, x, y, size, fill=WHITE, a=1):
        x, y = s.tf(x, y); P.T(s, txt, x, y, size, fill, a)

def amoeba(p, x, y, r, col, rim, ph, lobes=5, amp=.07):
    pts = []
    for k in range(44):
        th = 2 * math.pi * k / 44
        rr = r * (1 + amp * math.sin(lobes * th + ph) + amp * .5 * math.sin((lobes + 2) * th - ph * 1.3))
        pts.append((x + rr * math.cos(th), y + rr * math.sin(th)))
    p.PG(pts, col); p.LN(pts + [pts[0]], rim, 3)
    p.E(x - r * .3, y - r * .38, r * .22, r * .11, lerp(col, WHITE, .35))

R_OF = {"neutrophil": 62, "macrophage": 88, "tcell": 58, "bcell": 68, "rbc": 40, "cancer": 62}
def draw_cell(p, kind, x, y, t, act=0.0, amp=.07, r=None):
    r = r or R_OF.get(kind, 60)
    if kind == "neutrophil":
        amoeba(p, x, y, r, (150, 205, 235), (215, 238, 250), t * 2, 5, amp)
        for j in range(3):
            a = t * .3 + j * 2.09; p.E(x + math.cos(a) * r * .28, y + math.sin(a) * r * .28, r * .2, r * .17, (100, 70, 170))
    elif kind == "macrophage":
        amoeba(p, x, y, r, (240, 165, 110), (255, 208, 165), t * 1.6, 6, amp)
        p.E(x + r * .1, y + r * .05, r * .42, r * .3, (150, 80, 100)); p.E(x + r * .22, y + r * .08, r * .16, r * .14, (240, 165, 110))
    elif kind == "tcell":
        col = lerp((95, 150, 130), (110, 235, 165), act); rim = lerp((150, 190, 175), (190, 255, 215), act)
        for k in range(10):
            a = k * math.pi / 5 + t * .2; p.E(x + math.cos(a) * r * 1.04, y + math.sin(a) * r * 1.04, 6, 6, rim)
        p.E(x, y, r, r, col); p.E(x, y, r, r, None, rim, 3); p.E(x, y, r * .62, r * .62, lerp((40, 95, 80), (30, 125, 90), act))
        p.E(x - r * .3, y - r * .38, r * .2, r * .1, lerp(col, WHITE, .35))
    elif kind == "bcell":
        col = lerp((200, 170, 90), (255, 215, 100), act)
        amoeba(p, x, y, r, col, (255, 238, 170), t * 1.5, 4, .04); p.E(x, y, r * .6, r * .6, (170, 115, 25))
    elif kind == "cancer":
        amoeba(p, x, y, r, (176, 72, 196), (225, 150, 240), t * 2.2, 7, amp + .03)
        p.E(x + r * .05, y, r * .5, r * .5, (96, 28, 116))
    else:  # rbc
        p.cell(x, y, r * .6, wob=math.sin(t * 3))

def bacterium(p, x, y, ang, s=1.0, t=0):
    if s <= .03: return
    L = 62 * s; w = 24 * s; dx, dy = math.cos(ang) * L / 2, math.sin(ang) * L / 2
    fl = [(x - dx - math.cos(ang) * k * 10 * s + math.sin(ang) * math.sin(k * 1.2 + t * 6) * 7 * s,
           y - dy - math.sin(ang) * k * 10 * s - math.cos(ang) * math.sin(k * 1.2 + t * 6) * 7 * s) for k in range(1, 6)]
    p.LN([(x - dx, y - dy)] + fl, (110, 170, 50), 3 * s)
    p.LN([(x - dx, y - dy), (x + dx, y + dy)], (95, 165, 45), w); p.E(x - dx, y - dy, w / 2, w / 2, (95, 165, 45)); p.E(x + dx, y + dy, w / 2, w / 2, (95, 165, 45))
    p.LN([(x - dx * .8, y - dy * .8), (x + dx * .8, y + dy * .8)], (165, 225, 95), w * .45)

def virus(p, x, y, ang, s=1.0, t=0):
    if s <= .03: return
    r = 26 * s
    for k in range(12):
        a = k * math.pi / 6 + t * .4; p.LN([(x + math.cos(a) * r, y + math.sin(a) * r), (x + math.cos(a) * r * 1.6, y + math.sin(a) * r * 1.6)], (255, 190, 80), 4 * s)
        p.E(x + math.cos(a) * r * 1.65, y + math.sin(a) * r * 1.65, 5 * s, 5 * s, (255, 190, 80))
    p.E(x, y, r, r, (235, 140, 60)); p.E(x - r * .3, y - r * .3, r * .3, r * .2, (255, 200, 140))

def draw_target(p, kind, x, y, ang, s, t):
    if kind == "virus": virus(p, x, y, ang, s, t)
    elif kind == "cancer": draw_cell(p, "cancer", x, y, t, r=40 * s) if s > .03 else None
    else: bacterium(p, x, y, ang, s, t)

def antibody(p, x, y, ang, s=1.0, col=(120, 235, 255)):
    if s <= .03: return
    ex, ey = x + math.cos(ang) * 22 * s, y + math.sin(ang) * 22 * s
    p.LN([(x, y), (ex, ey)], col, 6 * s)
    for d in (-.65, .65):
        tx, ty = ex + math.cos(ang + d) * 20 * s, ey + math.sin(ang + d) * 20 * s
        p.LN([(ex, ey), (tx, ty)], col, 6 * s); p.E(tx, ty, 4 * s, 4 * s, col)

def diamond(p, x, y, s, col):
    p.PG([(x, y - s), (x + s * .8, y), (x, y + s), (x - s * .8, y)], col)

def tissue(p, t, cut=False):
    p.R(40, 470, 1040, 1150, 40, TISSUE)
    rnd = random.Random(9)
    for i in range(46):
        p.E(rnd.uniform(80, 1000), rnd.uniform(600, 1130), rnd.uniform(8, 26), rnd.uniform(8, 22), (46, 28, 58))
    p.R(40, 470, 1040, 556, 30, (224, 172, 152)); p.R(40, 520, 1040, 556, 16, (205, 150, 135))
    if cut: p.PG([(486, 462), (594, 462), (556, 562), (524, 562)], (18, 8, 20))

def vessel_floor(p, t):
    p.R(40, 1170, 1040, 1300, 55, (150, 64, 76)); p.R(52, 1182, 1028, 1288, 48, (64, 22, 40))
    for i in range(11):
        x = 70 + ((i * 90 + t * 85) % 930); p.cell(x, 1235 + ((i * 37) % 5 - 2) * 12, 24, wob=math.sin(t * 3 + i))

def path(pts, u):
    if u <= pts[0][0]: return pts[0][1], pts[0][2]
    for a, b in zip(pts, pts[1:]):
        if u <= b[0]:
            k = eio((u - a[0]) / max(1e-6, b[0] - a[0])); return a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k
    return pts[-1][1], pts[-1][2]
def pspeed(pts, u):
    x0, y0 = path(pts, u - .01); x1, y1 = path(pts, u + .01); return clamp(math.hypot(x1 - x0, y1 - y0) / 14)

def chip(p, txt, y, a=1, col=(40, 76, 106), size=44):
    if a <= 0: return
    w = len(txt) * size * 1.05 + 70; p.R(540 - w / 2, y - 42, 540 + w / 2, y + 42, 42, lerp(BG, col, a)); p.T(txt, 540, y, size, WHITE, a=a)

def title(p, txt, t):
    k = t - .15
    if k > 0:
        w, sz = fit(txt, 66, 900, 2); p.T(w, 540, 330, sz, WHITE, a=clamp(k / .2), sc=.2 + .8 * eob(k / .5))

def uu(t, D): return clamp((t - .3) / max(.5, D - 1.0))
SPOTS = [(300, 760), (480, 900), (660, 740), (780, 920), (380, 1010)]
STARTS = [250, 540, 830]

def sc_engulf(p, t, D, sc, seed):
    u = uu(t, D); p.z = 1.02 + .03 * u
    title(p, sc["title"], t)
    tissue(p, t, bool(sc.get("wound"))); vessel_floor(p, t)
    n = int(clamp(sc.get("count", 3), 1, 5)); m = min(3, n)
    akind = sc.get("actor", "neutrophil"); tkind = sc.get("target", "bacterium"); off = 34 if akind == "neutrophil" else 44
    owners = {i: i % m for i in range(n)}
    eat = {}; plans = []
    for j in range(m):
        mine = [i for i in range(n) if owners[i] == j]; pts = [(0, STARTS[j], 1235), (.05 + .03 * j, STARTS[j], 1235)]
        cur = .05 + .03 * j
        for q, i in enumerate(mine[:2]):
            a = .38 + .03 * j if q == 0 else .66 + .02 * j
            pts.append((a, SPOTS[i][0], SPOTS[i][1] + off)); eat[i] = (a + .02, a + .12)
            if q == 0 and len(mine) > 1: pts.append((a + .14, SPOTS[i][0], SPOTS[i][1] + off))
        pts.append((1, pts[-1][1], pts[-1][2])); plans.append(pts)
    pos = [path(pl, u) for pl in plans]
    for i in range(n):
        bx, by = SPOTS[i][0] + 6 * math.sin(t * 1.3 + i), SPOTS[i][1] + 6 * math.cos(t * 1.1 + 2 * i)
        if i in eat:
            a, b = eat[i]; k = clamp((u - a) / (b - a)); px, py = pos[owners[i]]
            bx += (px - bx) * eio(k); by += (py - by) * eio(k); s = 1 - eio(k)
        else: s = 1.0
        draw_target(p, tkind, bx, by, i * .9, s, t)
    for j in range(m):
        e = any(owners[i] == j and i in eat and eat[i][0] <= u <= eat[i][1] for i in range(n))
        draw_cell(p, akind, pos[j][0], pos[j][1], t + j, amp=.07 + .06 * pspeed(plans[j], u) + (.07 if e else 0))
    la, lb = sc.get("label_before", "① 集まる"), sc.get("label_after", "② 取り込んで分解する")
    chip(p, la if u < .36 else lb, 1330)

def sc_signal(p, t, D, sc, seed):
    u = uu(t, D); p.z = 1.03 + .04 * u; p.ox = -20 * u
    title(p, sc["title"], t)
    tissue(p, t, False); vessel_floor(p, t)
    fk, tk = sc.get("from", "macrophage"), sc.get("to", "tcell")
    FP = [(0, 90, 840), (.22, 380, 880), (.46, 380, 880), (.62, 590, 770), (1, 590, 770)]
    fx, fy = path(FP, u)
    TP = [(0, 1180, 600), (.35, 1180, 600), (.52, 860, 600), (1, 860, 600)]
    tx, ty = path(TP, u); act = clamp((u - .66) / .2)
    draw_cell(p, tk, tx, ty, t, act)
    draw_cell(p, fk, fx, fy, t, 1.0, .07 + .05 * pspeed(FP, u))
    if sc.get("antigen", True):
        for k2 in range(6):
            ak = clamp((u - .36 - .025 * k2) / .05)
            if ak > 0:
                a = k2 * math.pi / 3 + t * .3; rr = R_OF.get(fk, 70) + 12
                diamond(p, fx + math.cos(a) * rr, fy + math.sin(a) * rr, 12 * eob(ak), (255, 90, 90))
    if .62 < u < .9:
        pts = [(fx + (tx - fx) * q / 10, fy + (ty - fy) * q / 10) for q in range(11)]
        for q in range(0, 10, 2): p.LN([pts[q], pts[q + 1]], lerp(BG, GOOD, .9), 6)
    for r in range(3):
        rr = ((u - .66) * 420 - r * 45)
        if 0 < rr < 170 and u > .66: p.E(tx, ty, 60 + rr, 60 + rr, None, lerp(BG, GOOD, clamp(1 - rr / 170)), 4)
    labs = (sc.get("labels") or ["① 近づく", "② 目印を見せる", "③ 活性化する"])[:3]
    while len(labs) < 3: labs.append(labs[-1])
    cur = labs[0] if u < .34 else labs[1] if u < .62 else labs[2]
    chip(p, cur, 1330)

def f_curve(x, t0, w, peak):
    if x <= t0: return 0
    s = (x - t0) / w; return peak * s * math.exp(1 - s)

def sc_graph(p, t, D, sc, seed):
    u = uu(t, D); title(p, sc["title"], t)
    x0, x1, y0, y1 = 150, 950, 1180, 730
    p.R(100, 560, 980, 1260, 36, (22, 52, 80)); p.LN([(x0, y1 - 20), (x0, y0), (x1 + 10, y0)], SUB, 5)
    p.T(sc.get("y_label", "量"), 250, 600, 38, SUB); p.T(sc.get("x_label", "時間"), 930, 1225, 38, SUB)
    xf = clamp((u - .04) / .9)
    for mk in sc.get("markers", [])[:3]:
        xx = clamp(mk["x"], 0, 1)
        if xf >= xx:
            X = x0 + xx * (x1 - x0); a = clamp((xf - xx) / .05)
            for yy in range(y1, y0, 28): p.LN([(X, yy), (X, yy + 14)], lerp(BG, SUB, a * .7), 3)
            p.T(mk["label"], X, y1 - 75, 36, ACC, a=a)
    cols = [TEAL, ACC, GOOD]
    for ci, cv in enumerate(sc["curves"][:3]):
        pts = []; n = 400
        for i in range(n + 1):
            xx = i / n
            if xx > xf or xx < cv.get("t0", 0): continue
            pts.append((x0 + xx * (x1 - x0), y0 - f_curve(xx, cv.get("t0", .1), max(.03, cv.get("w", .15)), clamp(cv.get("peak", .5), .05, 1)) * (y0 - y1)))
        if len(pts) > 1: p.LN(pts, cols[ci], 9)
        if cv.get("label") and xf > cv.get("t0", 0) + cv.get("w", .15):
            xx = cv.get("t0", .1) + cv.get("w", .15); a = clamp((xf - xx) / .06)
            p.T(cv["label"], x0 + xx * (x1 - x0), y0 - clamp(cv.get("peak", .5), .05, 1) * (y0 - y1) - 36, 38, cols[ci], a=a)
    if sc.get("note"): p.T(wrap(sc["note"], 42, 900), 540, 1330, 42, WHITE, a=clamp((u - .6) / .1))

def sc_multiply(p, t, D, sc, seed):
    u = uu(t, D); p.z = 1.0 + .03 * u
    title(p, sc["title"], t)
    p.R(40, 470, 1040, 1150, 40, TISSUE)
    kind = sc.get("kind", "cancer"); dbl = int(clamp(sc.get("doublings", 6), 3, 7)); start = int(clamp(sc.get("start", 1), 1, 2))
    g = int(clamp((u - .08) / .8, 0, 1) * dbl); n = start * (2 ** g); R0 = 290; cx, cy = 540, 810
    rr = clamp(0.62 * R0 / math.sqrt(n), 9, 88); tg = .08 + (g / dbl) * .8 if dbl else 0
    for i in range(n):
        rd = R0 * math.sqrt((i + .5) / n); th = i * 2.39996
        new = i >= n // 2 and g > 0; sc_ = eob(((u - tg) / .08)) if new else 1
        x, y = cx + rd * math.cos(th), cy + rd * math.sin(th)
        if kind == "cancer":
            p.cell(x, y, rr * sc_, (176, 72, 196), (96, 28, 116), wob=math.sin(t * 2 + i))
        elif kind == "bacterium":
            bacterium(p, x, y, i * 1.3, clamp(rr / 40, .25, 1.2) * sc_, t)
        else:
            p.cell(x, y, rr * sc_, wob=math.sin(t * 2 + i))
    lab = sc.get("label", "細胞の数")
    p.T(lab, 330, 1240, 46, SUB, a=clamp((u - .08) / .1)); p.T(f"{n:,}", 720, 1240, 110, ACC, a=clamp((u - .08) / .1))
    if sc.get("caption"): chip(p, sc["caption"], 1315, a=clamp((u - .65) / .1))

SCENES.update({"engulf": sc_engulf, "signal": sc_signal, "graph": sc_graph, "multiply": sc_multiply})

def draw_subs(p, subs, lt):
    for (s0, e0, tx) in subs:
        if s0 - .05 <= lt <= e0 + .15:
            w, sz = fit(tx, 44, 880, 2); lines = w.count("\n") + 1; hh = 40 + lines * 58
            p.R(100, 1470 - hh / 2, 980, 1470 + hh / 2, 30, (8, 20, 36)); p.T(w, 540, 1470, sz, WHITE, sp=12)

# ---------------- rendering ----------------
_CTX = {}
def _frame(n):
    t = n / FPS; scs = _CTX["scenes"]; tot = _CTX["dur"]
    idx = max(i for i, (a, b, _) in enumerate(scs) if t >= a)
    a, b, sc = scs[idx]; lt = t - a
    p = PC(); SCENES[sc["type"]](p, lt, b - a, sc, idx * 7 + 3)
    al = clamp(lt / .25) * (clamp((b - t) / .25) if idx < len(scs) - 1 else 1)
    if al < 1:
        p.im = Image.blend(grad(), p.im, al); p.d = ImageDraw.Draw(p.im)
    draw_subs(p, sc.get("_subs", []), lt)
    p.R(0, 0, W * (t / tot), 12, 0, ACC)
    p.T(_CTX["handle"], 540, 1590, 34, SUB, a=.8)
    return p.im.reduce(S).tobytes()


def render(scenes, total, handle, out_path, workers=None):
    """scenes: [(start, end, scene_dict)] -> 音声なしの mp4"""
    _CTX.update(scenes=scenes, dur=total, handle=handle)
    n = int(total * FPS)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
                           "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", out_path],
                          stdin=subprocess.PIPE)
    with Pool(workers or os.cpu_count()) as pool:
        for b in pool.imap(_frame, range(n), chunksize=6):
            ff.stdin.write(b)
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg(映像)が失敗しました")


def snapshot(scenes, total, handle, t, path):
    _CTX.update(scenes=scenes, dur=total, handle=handle)
    Image.frombytes("RGB", (W, H), _frame(int(t * FPS))).save(path)
