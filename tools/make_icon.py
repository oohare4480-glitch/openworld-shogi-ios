# App Store 用のアイコン（1024px）と、起動した瞬間に出る画面を作る。
#   python tools/make_icon.py
#     → appstore/app-icon-1024.png  … 黄楊（つげ）の木の「王」の駒を、色とりどりの敵の軍の駒（将棋とチェス）が囲む絵
#     → appstore/splash-2732.png    … ゲームの背景と同じ色（#1a0906）の無地
#
# 駒の形・色・字体は、ゲームと同じものを使う:
#   - 将棋の駒の形 … ゲームの makeKomaPath と同じ五角形（角を少し丸める）
#   - チェスの駒の形 … www/index.html の CHESS_SHAPES と CHESS_BASE を、そのまま読んで描く
#   - 敵の軍の色 … ゲームの makeColor と同じく色相を変えた色を、小さくても見分けやすいよう少し明るくしたもの
#   - 駒の字 … ゲームと同じ筆の字体 Yuji Syuku（build/web-cache/fonts。tools/sync_web.py が取ってくる）
#   - 背景と駒の木目 … ゲームの木目の絵（www/wood-grain.jpeg）
# 敵の将棋の駒は、王のほうを向けて置く（将棋では駒の先が向きを表すため）。チェスの駒は立てたまま置く。
# 2倍の大きさ（2048px）で描いてから縮めて、ふちをなめらかにする。
# App Store のアイコンは透明な部分があると受け付けてもらえないので、透明さの無い絵（RGB）で保存する。
import colorsys, math, os, re, sys
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON = os.path.join(ROOT, "appstore", "app-icon-1024.png")
SPLASH = os.path.join(ROOT, "appstore", "splash-2732.png")
WOOD_FILE = os.path.join(ROOT, "www", "wood-grain.jpeg")
GAME = os.path.join(ROOT, "www", "index.html")
KOMA_FONT = os.path.join(ROOT, "build", "web-cache", "fonts", "yujisyuku", "YujiSyuku-Regular.ttf")
BG = (0x1a, 0x09, 0x06)
N = 2048  # 2倍で描いて、最後に 1024 に縮める

# まわりを囲む敵の駒。上から時計回りに。（種類、字か形、色相）
RING = [("koma", "歩", 168), ("chess", "CN", 280), ("koma", "金", 120),
        ("koma", "銀", 205), ("chess", "R", 352), ("chess", "B", 32)]
KING_SIZE = 0.54   # 真ん中の「王」の大きさ（絵の幅に対して）
KING_Y = 0.49      # 「王」の真ん中の高さ
RING_R = 0.38      # 囲む駒を置く円の半径
RING_SIZE = 0.215  # 囲む駒の大きさ


def hsl(h, s, l):
    r, g, b = colorsys.hls_to_rgb(h / 360, l, s)
    return (int(r * 255), int(g * 255), int(b * 255))


def rounded_poly(pts, r, n=10):
    """角を丸めた多角形の点の並び（ゲームの arcTo と同じように、角ごとに曲線でつなぐ）"""
    out = []
    m = len(pts)
    for i in range(m):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % m]

        def unit(a, b):
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            return dx / L, dy / L, L
        ux0, uy0, L0 = unit(p1, p0)
        ux2, uy2, L2 = unit(p1, p2)
        d = min(r, L0 / 2, L2 / 2)
        a = (p1[0] + ux0 * d, p1[1] + uy0 * d)
        b = (p1[0] + ux2 * d, p1[1] + uy2 * d)
        for k in range(n + 1):
            t = k / n
            out.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * b[0],
                        (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * b[1]))
    return out


def koma_pts(cx, cy, S, th, grow=0.0):
    """将棋の駒の形（ゲームの makeKomaPath と同じ）。th だけ回す。grow で縁の分だけ大きく・小さくする"""
    w, h = S * 0.86 + grow * 2, S * 0.92 + grow * 2
    base = [(0, -h * 0.52), (w * 0.44, -h * 0.16), (w * 0.37, h * 0.48), (-w * 0.37, h * 0.48), (-w * 0.44, -h * 0.16)]
    c, s = math.cos(th), math.sin(th)
    return rounded_poly([(cx + x * c - y * s, cy + x * s + y * c) for x, y in base], S * 0.05)


def mask_of(polys):
    m = Image.new("L", (N, N), 0)
    d = ImageDraw.Draw(m)
    for p in polys:
        d.polygon(p, fill=255)
    return m


def tiled(img, w, h):
    out = Image.new(img.mode, (w, h))
    y = 0
    while y < h:
        out.paste(img, (0, y))
        y += img.size[1]
    return out


def radial(cx, cy, r, inner, outer, power):
    """(cx, cy) を中心にした丸いぼかし（0〜255）。小さく作ってから広げる"""
    small = 256
    g = Image.new("L", (small, small))
    px = g.load()
    for yy in range(small):
        for xx in range(small):
            d = math.hypot((xx + 0.5) / small * N - cx, (yy + 0.5) / small * N - cy) / r
            v = max(0.0, 1 - d) ** power
            px[xx, yy] = int(outer + (inner - outer) * v)
    return g.resize((N, N), Image.BICUBIC)


def draw_koma(img, wood, cx, cy, S, th, char, font, fill=None, edge=(74, 52, 23), text=(36, 26, 14),
              side=(120, 86, 40), shadow=0.6, char_scale=0.60):
    """将棋の駒を1枚描く。fill が無ければ黄楊の木目で塗る（自分の軍の駒の色）"""
    deg = math.degrees(th)
    # 影
    sh = mask_of([koma_pts(cx + S * 0.03, cy + S * 0.07, S, th)]).filter(ImageFilter.GaussianBlur(S * 0.06))
    img.paste((0, 0, 0), (0, 0), sh.point(lambda v: int(v * shadow)))
    # 駒の厚み（少し下にずらした濃い色）
    img.paste(side, (0, 0), mask_of([koma_pts(cx, cy + S * 0.045, S, th)]))
    # 縁と面
    img.paste(edge, (0, 0), mask_of([koma_pts(cx, cy, S, th)]))
    face = mask_of([koma_pts(cx, cy, S, th, grow=-S * 0.018)])
    if fill is None:
        # 黄楊の木目: ゲームの木目の絵を縦にして、明るい黄色に染める
        t = wood.rotate(90, expand=True).convert("L")
        t = t.resize((N, int(t.size[1] * N / t.size[0])), Image.LANCZOS)
        t = ImageOps.autocontrast(tiled(t, N, N), cutoff=2)
        img.paste(ImageOps.colorize(t, (196, 152, 88), (240, 214, 158)), (0, 0), face)
    else:
        img.paste(fill, (0, 0), face)
    # 面の明るさ（上を明るく、下を少し暗く）
    grad = Image.linear_gradient("L").transpose(Image.FLIP_TOP_BOTTOM).resize((N, int(S)))
    gl = Image.new("L", (N, N), 0)
    gl.paste(grad, (0, int(cy - S * 0.5)))
    gl = gl.rotate(-deg, center=(cx, cy), resample=Image.BICUBIC)
    img.paste((255, 246, 222), (0, 0), ImageChops.multiply(gl, face).point(lambda v: int(v * 0.22)))
    img.paste((40, 24, 8), (0, 0), ImageChops.multiply(ImageOps.invert(gl), face).point(lambda v: int(v * 0.16)))
    # 字（漆で書いた字の下側に、わずかな光を入れる）
    f = ImageFont.truetype(font, int(S * char_scale))
    layer = Image.new("L", (N, N), 0)
    d = ImageDraw.Draw(layer)
    l, t_, r, b = d.textbbox((0, 0), char, font=f)
    d.text((cx - (l + r) / 2, cy + S * 0.05 - (t_ + b) / 2), char, font=f, fill=255)
    layer = layer.rotate(-deg, center=(cx, cy), resample=Image.BICUBIC)
    lit = layer.transform(layer.size, Image.AFFINE, (1, 0, 0, 0, 1, -S * 0.008))
    img.paste((255, 236, 190), (0, 0), ImageChops.multiply(lit, face).point(lambda v: int(v * 0.35)))
    img.paste(text, (0, 0), ImageChops.multiply(layer, face))


# ---------- チェスの駒（ゲームの CHESS_SHAPES をそのまま使う） ----------
def chess_shapes():
    src = open(GAME, encoding="utf-8").read()
    block = src[src.index("const CHESS_SHAPES = {"):src.index("const CHESS_BASE")]
    shapes = {}
    for m in re.finditer(r"\n  (\w+): \{(.*?)\n  \}", block, re.S):
        body = m.group(2)
        get = lambda key: (re.search(key + r': "([^"]+)"', body) or [None, None])[1]
        ball = re.search(r"ball: \[([^\]]+)\]", body)
        balls = re.search(r"balls: \[(\[.*?\])\]", body)
        shapes[m.group(1)] = dict(
            body=get("body"), cross=get("cross"), line=get("line"),
            ball=ball and [float(v) for v in ball.group(1).split(",")],
            balls=balls and [[float(v) for v in b.split(",")] for b in re.findall(r"\[([^\[\]]+)\]", balls.group(1))])
    base = re.search(r'const CHESS_BASE = "([^"]+)"', src).group(1)
    if not {"R", "CN", "B"} <= set(shapes):
        sys.exit("www/index.html にチェスの駒の形（CHESS_SHAPES）が見つかりません。ゲームの書き方が変わったかもしれません")
    return shapes, base


def flatten(d, seg=18):
    """SVG の線（M L C Q Z）を、点の並び（いくつかの形）にする。曲線は細かい直線に分ける"""
    toks = re.findall(r"[MLCQZ]|-?\d*\.?\d+", d)
    shapes, cur, i, cmd, pos = [], [], 0, None, (0, 0)
    while i < len(toks):
        if toks[i] in "MLCQZ":
            cmd = toks[i]
            i += 1
            if cmd == "Z":
                if cur:
                    shapes.append(cur)
                    cur = []
                continue
        nums = [float(v) for v in toks[i:i + {"M": 2, "L": 2, "C": 6, "Q": 4}[cmd]]]
        i += len(nums)
        if cmd == "M":
            if cur:
                shapes.append(cur)
            cur, pos, cmd = [tuple(nums)], tuple(nums), "L"
        elif cmd == "L":
            cur.append(tuple(nums))
            pos = tuple(nums)
        elif cmd == "C":
            x1, y1, x2, y2, x, y = nums
            for k in range(1, seg + 1):
                t = k / seg
                u = 1 - t
                cur.append((u ** 3 * pos[0] + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x,
                            u ** 3 * pos[1] + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y))
            pos = (x, y)
        elif cmd == "Q":
            x1, y1, x, y = nums
            for k in range(1, seg + 1):
                t = k / seg
                u = 1 - t
                cur.append((u * u * pos[0] + 2 * u * t * x1 + t * t * x, u * u * pos[1] + 2 * u * t * y1 + t * t * y))
            pos = (x, y)
    if cur:
        shapes.append(cur)
    return shapes


def circle(cx, cy, r, n=40):
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def draw_chess(img, shapes, base, cx, cy, S, kind, fill, edge, line_col, band):
    """チェスの駒を1枚、立てたまま描く。100×100 の枠を S の大きさにして、(cx, cy) を真ん中にする"""
    sh = shapes[kind]
    polys = flatten(sh["body"])
    if sh["cross"]:
        polys += flatten(sh["cross"])
    if sh["ball"]:
        polys.append(circle(*sh["ball"]))
    if sh["balls"]:
        polys += [circle(*b) for b in sh["balls"]]
    tf = lambda p, ox=0.0, oy=0.0: (cx + ox + (p[0] - 50) / 100 * S, cy + oy + (p[1] - 52) / 100 * S)
    every = [[tf(p) for p in poly] for poly in flatten(base) + polys]
    # 影
    shadow = mask_of([[tf(p, S * 0.03, S * 0.06) for p in poly] for poly in flatten(base) + polys])
    img.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(S * 0.05)).point(lambda v: int(v * 0.6)))
    # 塗って、左から光が当たったような陰影を付ける（ゲームの駒も左が明るい）
    body = mask_of(every)
    img.paste(fill, (0, 0), body)
    ramp = Image.linear_gradient("L").rotate(90, expand=True).resize((int(S), N))  # 左が明るく、右が暗い
    lr = Image.new("L", (N, N), 128)
    lr.paste(ramp, (int(cx - S / 2), 0))
    img.paste((255, 255, 255), (0, 0), ImageChops.multiply(lr.point(lambda v: max(0, v - 128) * 2), body).point(lambda v: int(v * 0.30)))
    img.paste((0, 0, 0), (0, 0), ImageChops.multiply(lr.point(lambda v: max(0, 128 - v) * 2), body).point(lambda v: int(v * 0.28)))
    # 縁取り、台座の帯（どの軍かの色）、飾り線
    d = ImageDraw.Draw(img)
    w = max(2, int(S * 0.035))
    for pts in every:
        d.line(pts + [pts[0]], fill=edge, width=w, joint="curve")
    d.polygon([tf(p) for p in [(23, 81.5), (77, 81.5), (77, 85.5), (23, 85.5)]], fill=band)
    if sh["line"]:
        for poly in flatten(sh["line"]):
            d.line([tf(p) for p in poly], fill=line_col, width=max(2, int(S * 0.025)), joint="curve")


def make_icon():
    for f in (WOOD_FILE, GAME):
        if not os.path.exists(f):
            sys.exit(f"{f} がありません（先に python tools/sync_web.py を動かしてください）")
    if not os.path.exists(KOMA_FONT):
        sys.exit(f"字体がありません: {KOMA_FONT}（先に python tools/sync_web.py を動かすと取ってきます）")
    wood = Image.open(WOOD_FILE).convert("RGB")
    shapes, base = chess_shapes()
    # 背景: ゲームの木目を、少し赤みのある暗さにして、真ん中を金色にほんのり明るく、四隅を暗く
    t = wood.resize((N, int(wood.size[1] * N / wood.size[0])), Image.LANCZOS)
    img = Image.blend(tiled(t, N, N), Image.new("RGB", (N, N), BG), 0.25)
    cx, cy = N * 0.5, N * KING_Y
    img.paste((236, 178, 98), (0, 0), radial(cx, cy, N * 0.62, 255, 0, 1.25).point(lambda v: int(v * 0.55)))
    img.paste((8, 3, 2), (0, 0), radial(N / 2, N / 2, N * 0.80, 0, 255, 2.4).point(lambda v: int(v * 0.7)))
    # まわりの敵の駒（上から時計回り）
    for i, (kind, what, hue) in enumerate(RING):
        phi = -math.pi / 2 + i * 2 * math.pi / len(RING)
        x, y = cx + RING_R * N * math.cos(phi), cy + RING_R * N * math.sin(phi)
        if kind == "koma":
            draw_koma(img, wood, x, y, N * RING_SIZE, phi - math.pi / 2, what, KOMA_FONT,
                      fill=hsl(hue, 0.50, 0.50), edge=hsl(hue, 0.60, 0.13), text=hsl(hue, 0.35, 0.93),
                      side=hsl(hue, 0.55, 0.16), char_scale=0.58)
        else:
            draw_chess(img, shapes, base, x, y, N * RING_SIZE * 1.15, what, fill=hsl(hue, 0.50, 0.50),
                       edge=hsl(hue, 0.60, 0.10), line_col=hsl(hue, 0.35, 0.90), band=hsl(hue, 0.70, 0.72))
    # 真ん中の「王」（自分の軍の駒。黄楊の木に黒い字）
    draw_koma(img, wood, cx, cy, N * KING_SIZE, 0.0, "王", KOMA_FONT, shadow=0.8)
    out = img.resize((1024, 1024), Image.LANCZOS).convert("RGB")
    os.makedirs(os.path.dirname(ICON), exist_ok=True)
    out.save(ICON, optimize=True)
    print(f"アイコン: {ICON}（{out.size[0]}×{out.size[1]}、{out.mode}）")


def main():
    make_icon()
    Image.new("RGB", (2732, 2732), BG).save(SPLASH, optimize=True)
    print(f"起動画面: {SPLASH}（2732×2732、#1a0906 の無地）")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
