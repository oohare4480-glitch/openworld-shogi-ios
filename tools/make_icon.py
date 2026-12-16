# App Store 用のアイコン（1024px）と、起動した瞬間に出る画面を作る。
#   python tools/make_icon.py
#     → appstore/app-icon-1024.png  … ウェブ版のアイコン（OWS の favicon-512x512.png。黒地に O・W・S）を2倍にしたもの
#     → appstore/splash-2732.png    … ゲームの背景と同じ色（#1a0906）の無地
#
# 元のアイコンは 512px しかないので、そのまま2倍にすると字のふちがぼやける。
# 黒地に3色の字が離れて並んでいるだけの絵なので、色ごとに「どれだけ塗られているか」を取り出して2倍にし、
# ふちを元と同じくらいの細さに締め直してから、色を塗り直す。
# App Store のアイコンは透明な部分があると受け付けてもらえないので、透明さの無い絵（RGB）で保存する。
import os, sys, urllib.request
from PIL import Image, ImageChops

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = "https://raw.githubusercontent.com/oohare4480-glitch/OWS/main/favicon-512x512.png"
CACHE = os.path.join(ROOT, "build", "web-cache", "favicon-512x512.png")
ICON = os.path.join(ROOT, "appstore", "app-icon-1024.png")
SPLASH = os.path.join(ROOT, "appstore", "splash-2732.png")
COLORS = [(234, 77, 70), (89, 188, 227), (102, 196, 102)]   # O の赤、W の青、S の緑（地は黒）
BG = (0x1a, 0x09, 0x06)


def source():
    if not os.path.exists(CACHE):
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        req = urllib.request.Request(SRC, headers={"User-Agent": "openworld-shogi-ios"})
        with urllib.request.urlopen(req, timeout=120) as r, open(CACHE, "wb") as f:
            f.write(r.read())
    return Image.open(CACHE).convert("RGB")


def main():
    im = source()
    w, h = im.size
    px = im.load()
    # 色ごとの「塗られ具合」（0〜255）。ふちの点は、その色と黒が混ざったものなので、明るさの割合で測る
    masks = [Image.new("L", (w, h), 0) for _ in COLORS]
    mp = [m.load() for m in masks]
    for y in range(h):
        for x in range(w):
            p = px[x, y]
            if max(p) < 6:
                continue
            best, cov = 0, -1.0
            for i, c in enumerate(COLORS):
                # この色の向きにどれだけ伸びているか（黒からその色までの線に、点を落とした位置）
                t = sum(a * b for a, b in zip(p, c)) / sum(b * b for b in c)
                err = sum((a - t * b) ** 2 for a, b in zip(p, c))
                if cov < 0 or err < best_err:
                    best, cov, best_err = i, t, err
            mp[best][x, y] = max(0, min(255, round(cov * 255)))
    out = Image.new("RGB", (w * 2, h * 2), (0, 0, 0))
    for c, m in zip(COLORS, masks):
        big = m.resize((w * 2, h * 2), Image.LANCZOS)
        # 2倍にすると、ふちのぼかしも2倍の幅になる。真ん中（128）を中心に傾きを2倍にして、元の細さに戻す
        big = big.point(lambda v: max(0, min(255, round((v - 128) * 2 + 128))))
        out = Image.composite(Image.new("RGB", out.size, c), out, big)
    os.makedirs(os.path.dirname(ICON), exist_ok=True)
    out.save(ICON, optimize=True)
    # 元を2倍にしただけのものと比べて、形が変わっていないか（明るさの差が大きい点が少ないか）を確かめる
    ref = im.resize(out.size, Image.LANCZOS)
    diff = ImageChops.difference(out.convert("L"), ref.convert("L"))
    off = sum(1 for v in diff.getdata() if v > 96) / (out.size[0] * out.size[1])
    print(f"アイコン: {ICON}（{out.size[0]}×{out.size[1]}、RGB。元と大きく違う点 {off:.2%}）")
    if off > 0.01:
        sys.exit("元の絵と形が違いすぎます。作り方を見直してください")
    Image.new("RGB", (2732, 2732), BG).save(SPLASH, optimize=True)
    print(f"起動画面: {SPLASH}（2732×2732、#1a0906 の無地）")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
