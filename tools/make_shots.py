# App Store のスクショ（宣伝用の絵）を作る。www/ のゲームを Chromium（Playwright）で開いて画面を撮り、
# 見出しと木目の背景を付ける。Windows で動かす。
#
#   python tools/make_shots.py          → build/appstore-shots/ に
#        iphone_ja_1〜4.png・iphone_en_1〜4.png（6.9インチ 1290×2796）
#        ipad_ja_1〜4.png・ipad_en_1〜4.png（13インチ 2048×2732）
#   python tools/make_shots.py --raw    … 画面を撮るところだけ（build/appstore-shots/raw/）
#   python tools/make_shots.py --frame  … 撮ってある画面に、見出しを付けるところだけ
#   python tools/make_shots.py --slides 1,3  … 1枚目と3枚目だけ撮り直す（見出しは全部付け直す）
#
# ゲームは外につながないようにして開く（ネット対戦には入らない）。AI の動きは Math.random で決まるので、
# 毎回同じ絵になるよう、決まった数から乱数を作る（SEED）。
# 見出しの字体は、www/fonts を作るときに取ってきた元の字体（build/web-cache/fonts。tools/sync_web.py が置く）を使う。
# 前提: pip install playwright pillow、python -m playwright install chromium
import functools, http.server, os, sys, threading
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WWW = os.path.join(ROOT, "www")
OUT = os.path.join(ROOT, "build", "appstore-shots")
RAW = os.path.join(OUT, "raw")
FONTS = os.path.join(ROOT, "build", "web-cache", "fonts")
F_JA_HEAD = os.path.join(FONTS, "shipporiminchob1", "ShipporiMinchoB1-ExtraBold.ttf")
F_JA_SUB = os.path.join(FONTS, "shipporiminchob1", "ShipporiMinchoB1-Bold.ttf")
F_EN = os.path.join(FONTS, "playfairdisplay", "PlayfairDisplay[wght].ttf")
SS = 2  # 見出しは2倍の大きさで描いてから縮める（字のふちを、なめらかにするため）

# 端末ごとの大きさ。view はゲームを開く画面の大きさ（iPhone 17 Pro Max・iPad Pro 12.9 の論理サイズ）、
# size はできあがりの絵の大きさ（App Store の決まり）
DEVICES = {
    "iphone": dict(view=(430, 932), scale=3, size=(1290, 2796), shot_w=0.80, head=0.074, sub=0.036, top=0.052),
    "ipad": dict(view=(1024, 1366), scale=2, size=(2048, 2732), shot_w=0.80, head=0.058, sub=0.028, top=0.040),
}

# 1枚ずつの中身（scene はゲームのどの場面を撮るか）
SLIDES = [
    dict(scene="battle", ja=("最大200軍が、", "同時に戦う"), ja_sub="480×480マスのバトルロワイヤル",
         en=("Up to 200 armies", "fight at once"), en_sub="A battle royale on a 480×480 board"),
    dict(scene="army", ja=("自軍を率いて、", "敵の王を討て"), ja_sub="王を討つたび、動ける範囲が広がる",
         en=("Lead your army,", "take their kings"), en_sub="Every king you take widens your zone"),
    dict(scene="mixed", ja=("将棋とチェスが", "入り乱れる"), ja_sub="取った駒は、どちらも自分の持ち駒に",
         en=("Shogi and chess,", "side by side"), en_sub="Every captured piece joins your hand"),
    dict(scene="title", ja=("将棋・チェス・", "将棋×チェス"), ja_sub="AI対戦と観戦は、電波がなくても遊べる",
         en=("Shogi, chess,", "or both"), en_sub="Play vs AI or watch, even offline"),
]

SEED = """(() => { let a = %d; Math.random = function () { a |= 0; a = a + 0x6D2B79F5 | 0;
  let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
  return ((t ^ t >>> 14) >>> 0) / 4294967296; }; })();"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def buttons(pg):
    return [x for x in pg.evaluate("[...document.querySelectorAll('button')].map(b => (b.innerText.trim() || b.title))") if x]


def click(pg, text):
    pg.locator("button", has_text=text).first.click(timeout=5000)


def zoom_out(pg, steps):
    """盤を引いて見る。ゲームは、ホイールがマウスのものか、タッチパッドのもの（こちらは移動になる）かを
    動きの量で見分けていて、画面の細かさ（3倍など）によっては移動と受け取られてしまう。
    そこで、行単位のホイール（いつもマウスの扱いになる）を、盤の真ん中に直接送る。1回で 1.12 の3乗だけ引く"""
    for _ in range(steps):
        pg.evaluate("""() => {
          const c = [...document.querySelectorAll("canvas")].sort((a, b) => b.width * b.height - a.width * a.height)[0];
          const r = c.getBoundingClientRect();
          c.dispatchEvent(new WheelEvent("wheel", { deltaY: 9, deltaMode: 1, clientX: r.x + r.width / 2,
                                                     clientY: r.y + r.height / 2, bubbles: true, cancelable: true }));
        }""")
        pg.wait_for_timeout(150)
    pg.wait_for_timeout(800)


# 盤の絵（いちばん大きい canvas）の端に、盤の外（黒いところ）が何ピクセル映っているかを、上下左右それぞれ数える
EDGE_JS = """() => {
  const c = [...document.querySelectorAll("canvas")].sort((a, b) => b.width * b.height - a.width * a.height)[0];
  const r = c.getBoundingClientRect();
  const W = c.width, H = c.height;
  const d = c.getContext("2d").getImageData(0, 0, W, H).data;
  const dark = (x, y) => { const i = (y * W + x) * 4; return d[i] + d[i + 1] + d[i + 2] < 150; };
  const row = (y) => { let n = 0, k = 0; for (let x = 0; x < W; x += 4, k++) if (dark(x, y)) n++; return n / k; };
  const col = (x) => { let n = 0, k = 0; for (let y = 0; y < H; y += 4, k++) if (dark(x, y)) n++; return n / k; };
  const run = (len, f, rev) => { let k = 0; for (let i = 0; i < len; i++) { if (f(rev ? len - 1 - i : i) < 0.9) break; k++; } return k; };
  const s = W / r.width;
  return { top: run(H, row, false) / s, bottom: run(H, row, true) / s, left: run(W, col, false) / s, right: run(W, col, true) / s,
           x: r.x + r.width / 2, y: r.y + r.height / 2 };
}"""


def pan_off_edge(pg):
    """観戦の絵に盤の外（黒いところ）が映っていたら、その分だけ盤を引きずって、盤の中だけが映るようにする"""
    for _ in range(3):
        e = pg.evaluate(EDGE_JS)
        # 上に盤の外が映っていたら、見えるところを下へ動かす（左なら右へ）
        dx = ((e["left"] + 24) if e["left"] > 0 else 0) - ((e["right"] + 24) if e["right"] > 0 else 0)
        dy = ((e["top"] + 24) if e["top"] > 0 else 0) - ((e["bottom"] + 24) if e["bottom"] > 0 else 0)
        if not dx and not dy:
            return
        # 盤を (−dx, −dy) の向きに引きずると、見えるところが (dx, dy) の向きに動く
        pg.mouse.move(e["x"], e["y"])
        pg.mouse.down()
        pg.mouse.move(e["x"] - dx, e["y"] - dy, steps=12)
        pg.mouse.up()
        pg.wait_for_timeout(600)


def scene(pg, name, lang, dev):
    ja = lang == "ja"
    if name == "title":
        pg.wait_for_timeout(500)
        return
    if name == "battle":
        click(pg, "観戦する" if ja else "Watch")
        pg.wait_for_timeout(15000)
        zoom_out(pg, 6 if dev == "iphone" else 5)  # たくさんの軍の陣地が見えるところまで引く
        pan_off_edge(pg)
        return
    if name in ("army", "mixed"):
        if name == "mixed":
            click(pg, "将棋×チェス" if ja else "Mixed")
            pg.wait_for_timeout(300)
        click(pg, "AI")
        pg.wait_for_timeout(600)
        if name == "mixed":
            click(pg, "チェス軍で戦う" if ja else "Lead a chess army")
            pg.wait_for_timeout(300)
        click(pg, "参戦" if ja else "Join battle")
        pg.wait_for_timeout(2500)
        # 十字ボタンの「前」で全軍を進ませ、進軍を4倍にして、敵とぶつかるところまで進める。
        # 十字ボタンの並び: ×1・×4・×16・×32・左・右・左前・前・右前・左・止・右・左後・後・右後
        pad = pg.locator('[role=group][aria-label="進軍倍率"], [role=group][aria-label="March speed"]').locator("xpath=..")
        pad.locator("button").nth(7).click(timeout=5000)
        pg.wait_for_timeout(500)
        pad.locator("button", has_text="×4").click(timeout=5000)
        pg.wait_for_timeout(9000 if name == "army" else 12000)
        return
    raise SystemExit("知らない場面: " + name)


def capture(seed, only=None):
    from playwright.sync_api import sync_playwright
    os.makedirs(RAW, exist_ok=True)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=WWW))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    with sync_playwright() as p:
        b = p.chromium.launch()
        for dev, d in DEVICES.items():
            for lang in ("ja", "en"):
                for i, sl in enumerate(SLIDES, 1):
                    if only and i not in only:
                        continue
                    ctx = b.new_context(viewport={"width": d["view"][0], "height": d["view"][1]}, device_scale_factor=d["scale"],
                                        is_mobile=True, has_touch=True, locale="ja-JP" if lang == "ja" else "en-US")
                    ctx.add_init_script(SEED % (seed + i))
                    # 外には一切つながない（字体も React もアプリの中のものだけで動くことの確かめにもなる）
                    ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
                    pg = ctx.new_page()
                    errors = []
                    pg.on("pageerror", lambda e: errors.append(str(e)))
                    pg.goto(url, wait_until="load")
                    pg.evaluate("document.fonts.ready.then(() => true)")
                    pg.wait_for_timeout(800)
                    want = "日本語" if lang == "ja" else "EN"
                    click(pg, want)
                    pg.wait_for_timeout(300)
                    scene(pg, sl["scene"], lang, dev)
                    path = os.path.join(RAW, f"{dev}_{lang}_{i}.png")
                    pg.screenshot(path=path)
                    if errors:
                        raise SystemExit(f"ゲームでエラーが出ました（{dev} {lang} {sl['scene']}）: {errors[:3]}")
                    print("撮った:", os.path.relpath(path, ROOT), flush=True)
                    ctx.close()
        b.close()
    srv.shutdown()


# ---------- 見出しを付ける ----------
def font(path, size, weight=None):
    f = ImageFont.truetype(path, size)
    if weight:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def background(size):
    # ゲームと同じ木目を敷いて、上を暗くする（見出しが読みやすいように）
    w, h = size
    wood = Image.open(os.path.join(WWW, "wood-grain.jpeg")).convert("RGB")
    k = w / wood.size[0]
    wood = wood.resize((w, max(1, int(wood.size[1] * k))), Image.LANCZOS)
    bg = Image.new("RGB", size)
    y = 0
    while y < h:
        bg.paste(wood, (0, y))
        y += wood.size[1]
    shade = Image.new("L", (1, h))
    for yy in range(h):
        t = yy / h
        shade.putpixel((0, yy), int(205 - 95 * min(1, t / 0.45)))  # 上ほど暗い
    shade = shade.resize(size)
    return Image.composite(Image.new("RGB", size, (16, 6, 3)), bg, shade)


def gold_text(canvas, xy_center_top, text, fnt):
    """ゲームのタイトルと同じ、金色のグラデーションの字（影つき）を真ん中そろえで描く"""
    tmp = ImageDraw.Draw(Image.new("L", (1, 1)))
    l, t, r, b = (int(round(v)) for v in tmp.textbbox((0, 0), text, font=fnt))
    tw, th = r - l, b - t
    x = int(xy_center_top[0] - tw / 2) - l
    y = int(xy_center_top[1]) - t
    mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(mask).text((x, y), text, font=fnt, fill=255)
    # 影
    sh = mask.filter(ImageFilter.GaussianBlur(fnt.size * 0.10))
    canvas.paste(Image.new("RGB", canvas.size, (0, 0, 0)), (0, int(fnt.size * 0.04)), sh.point(lambda v: int(v * 0.85)))
    # 金のグラデーション（上から #FFF3CC → #F2D68E → #C99F57 → #8B6831）
    stops = [(0, (255, 243, 204)), (0.36, (242, 214, 142)), (0.72, (201, 159, 87)), (1, (139, 104, 49))]
    grad = Image.new("RGB", (1, th + 2))
    for yy in range(th + 2):
        f = yy / (th + 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= f <= t1:
                u = (f - t0) / (t1 - t0)
                grad.putpixel((0, yy), tuple(int(a + (b2 - a) * u) for a, b2 in zip(c0, c1)))
                break
    layer = Image.new("RGB", canvas.size, (0, 0, 0))
    layer.paste(grad.resize((canvas.size[0], th + 2)), (0, y + t))
    canvas.paste(layer, (0, 0), mask)
    return y + t + th


def plain_text(canvas, xy_center_top, text, fnt, color):
    d = ImageDraw.Draw(canvas)
    l, t, r, b = (int(round(v)) for v in d.textbbox((0, 0), text, font=fnt))
    x = int(xy_center_top[0] - (r - l) / 2) - l
    sh = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(sh).text((x, int(xy_center_top[1]) - t), text, font=fnt, fill=255)
    canvas.paste(Image.new("RGB", canvas.size, (0, 0, 0)), (0, 3), sh.filter(ImageFilter.GaussianBlur(fnt.size * 0.12)))
    d.text((x, int(xy_center_top[1]) - t), text, font=fnt, fill=color)
    return int(xy_center_top[1]) + (b - t)


def rounded(im, radius):
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, im.size[0] - 1, im.size[1] - 1), radius=radius, fill=255)
    return m


def frame():
    for dev, d in DEVICES.items():
        W, H = d["size"]
        for lang in ("ja", "en"):
            for i, sl in enumerate(SLIDES, 1):
                raw = Image.open(os.path.join(RAW, f"{dev}_{lang}_{i}.png")).convert("RGB")
                big = background((W * SS, H * SS))
                # 見出し（2行）と、その下の説明
                if lang == "ja":
                    fh, fs = font(F_JA_HEAD, int(W * d["head"] * SS)), font(F_JA_SUB, int(W * d["sub"] * SS))
                else:
                    fh, fs = font(F_EN, int(W * d["head"] * 1.08 * SS), 700), font(F_EN, int(W * d["sub"] * 1.08 * SS), 500)
                lines, sub = sl[lang], sl[lang + "_sub"]
                y = H * d["top"] * SS
                for ln in lines:
                    y = gold_text(big, (W * SS / 2, y), ln, fh) + fh.size * 0.22
                y = plain_text(big, (W * SS / 2, y + fs.size * 0.35), sub, fs, (227, 194, 126))
                head_bottom = y / SS
                out = big.resize((W, H), Image.LANCZOS)
                # ゲームの画面（角を丸め、金のふちと影を付ける）。下の余白は少しだけ
                sw = int(W * d["shot_w"])
                sh = int(sw * raw.size[1] / raw.size[0])
                gap = int(W * 0.035)
                top = int(head_bottom + gap)
                if top + sh > H - gap:  # 入りきらないときは、縦に合わせて縮める
                    sh = H - gap - top
                    sw = int(sh * raw.size[0] / raw.size[1])
                shot = raw.resize((sw, sh), Image.LANCZOS)
                x = (W - sw) // 2
                rad = int(sw * (0.075 if dev == "iphone" else 0.035))
                shadow = Image.new("L", (W, H), 0)
                ImageDraw.Draw(shadow).rounded_rectangle((x, top + 18, x + sw, top + sh + 18), radius=rad, fill=200)
                out.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), shadow.filter(ImageFilter.GaussianBlur(28)))
                bw = max(4, W // 300)  # 金のふち
                ImageDraw.Draw(out).rounded_rectangle((x - bw, top - bw, x + sw + bw, top + sh + bw), radius=rad + bw, fill=(201, 169, 106))
                out.paste(shot, (x, top), rounded(shot, rad))
                path = os.path.join(OUT, f"{dev}_{lang}_{i}.png")
                out.save(path, optimize=True)
                print("できた:", os.path.relpath(path, ROOT), out.size, flush=True)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    for f in (F_JA_HEAD, F_JA_SUB, F_EN):
        if not os.path.exists(f):
            sys.exit(f"字体がありません: {f}（先に python tools/sync_web.py を動かすと取ってきます）")
    args = sys.argv[1:]
    seed = int(args[args.index("--seed") + 1]) if "--seed" in args else 20261217
    only = {int(v) for v in args[args.index("--slides") + 1].split(",")} if "--slides" in args else None
    if "--frame" not in args:
        capture(seed, only)
    if "--raw" not in args:
        frame()


if __name__ == "__main__":
    main()
