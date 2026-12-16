# ゲームの中身（www/）を、公開中のウェブ版（GitHub の oohare4480-glitch/OWS。openworldshogi.com の元）から作り直す。
#
#   python tools/sync_web.py              … OWS の main の最新を取ってきて www/ を作り直す
#   python tools/sync_web.py --src DIR    … 手元のフォルダ（index.html と wood-grain.jpeg があるところ）から作る
#
# iPhone アプリでは、電波がなくても AI 対戦・観戦ができるように、ゲームが外から読み込んでいたものを中に入れる:
#   - React（jsDelivr から読んでいた）     → www/vendor/ に入れる（版は REACT_VERSION で固定）
#   - 字体（Google Fonts から読んでいた）  → www/fonts/ に入れる。ゲームで使う文字だけに減らす（元は1つ15MBあるため）
#   - 利用規約・プライバシーポリシーへのリンク → openworldshogi.com のページを Safari で開く
#     （アプリの中のページ「/privacy.html」は無いので、そのままでは何も起きない）
# ネット対戦は、ウェブ版と同じサーバー（Render.com）につなぐ。
#
# 直し方（PATCHES）は、どれも元の文にちょうど1回ずつ当たることを確かめる。ウェブ版が変わって当たらなくなったら止まるので、
# そのときは PATCHES を新しい文に合わせて直す。
# 前提: pip install fonttools brotli
import argparse, hashlib, io, json, os, re, shutil, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WWW = os.path.join(ROOT, "www")
CACHE = os.path.join(ROOT, "build", "web-cache")   # 取ってきた字体などを置いておく（GitHub には上げない）
REPO = "oohare4480-glitch/OWS"
SITE = "https://openworldshogi.com"
FILES = ["index.html", "wood-grain.jpeg"]           # ウェブ版からアプリに入れるもの
REACT_VERSION = "18.3.1"
UA = "openworld-shogi-ios"

# 字体（どれも SIL Open Font License。ライセンスの文を一緒に入れる）。
# ウェブ版が Google Fonts に頼んでいた太さと同じものを入れる（Shippori Mincho B1 は 500・700・800、Playfair Display は 500〜700）
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = [
    # (ウェブ版での名前, 太さ, 元のファイル, 作るファイル)
    ("Shippori Mincho B1", "500", "shipporiminchob1/ShipporiMinchoB1-Medium.ttf", "ShipporiMinchoB1-Medium.woff2"),
    ("Shippori Mincho B1", "700", "shipporiminchob1/ShipporiMinchoB1-Bold.ttf", "ShipporiMinchoB1-Bold.woff2"),
    ("Shippori Mincho B1", "800", "shipporiminchob1/ShipporiMinchoB1-ExtraBold.ttf", "ShipporiMinchoB1-ExtraBold.woff2"),
    ("Playfair Display", "500 700", "playfairdisplay/PlayfairDisplay[wght].ttf", "PlayfairDisplay.woff2"),
    ("Yuji Syuku", "400", "yujisyuku/YujiSyuku-Regular.ttf", "YujiSyuku-Regular.woff2"),
]
LICENSES = {"shipporiminchob1": "OFL-ShipporiMinchoB1.txt", "playfairdisplay": "OFL-PlayfairDisplay.txt",
            "yujisyuku": "OFL-YujiSyuku.txt"}

# (何のための直しか, 元の文, 新しい文)
PATCHES = [
    ("字体を Google Fonts ではなくアプリの中から読む",
     '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
     '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
     '<link href="https://fonts.googleapis.com/css2?family=Shippori+Mincho+B1:wght@500;700;800&family=Playfair+Display:wght@500;600;700&family=Yuji+Syuku&display=swap" rel="stylesheet">',
     '<link href="/fonts/fonts.css" rel="stylesheet">'),
    ("React を jsDelivr ではなくアプリの中から読む",
     '<script src="https://cdn.jsdelivr.net/npm/react@18/umd/react.production.min.js" crossorigin="anonymous"></script>\n'
     '<script src="https://cdn.jsdelivr.net/npm/react-dom@18/umd/react-dom.production.min.js" crossorigin="anonymous"></script>',
     '<script src="/vendor/react.production.min.js"></script>\n'
     '<script src="/vendor/react-dom.production.min.js"></script>'),
    ("利用規約は openworldshogi.com のページを Safari で開く",
     'href: "/terms.html"', f'href: "{SITE}/terms.html"'),
    ("プライバシーポリシーは openworldshogi.com のページを Safari で開く",
     'href: "/privacy.html"', f'href: "{SITE}/privacy.html"'),
]


def fetch(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read()
        except Exception as e:  # つながらないときは、少し待ってやり直す
            if i == tries - 1:
                raise SystemExit(f"取ってこられませんでした: {url}（{e}）")
            time.sleep(3)


def cached(url, name):
    """一度取ってきたものは build/web-cache に置いておき、次からはそれを使う"""
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = fetch(url)
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    return path


def latest_commit():
    out = subprocess.run(["git", "ls-remote", f"https://github.com/{REPO}.git", "refs/heads/main"],
                         capture_output=True, text=True, timeout=120).stdout.split()
    if not out:
        raise SystemExit(f"{REPO} の main が見つかりません")
    return out[0]


def commit_date(sha):
    try:
        d = json.loads(fetch(f"https://api.github.com/repos/{REPO}/commits/{sha}"))
        return d["commit"]["committer"]["date"]
    except SystemExit:
        return ""


def patch(html):
    for why, old, new in PATCHES:
        n = html.count(old)
        if n != 1:
            raise SystemExit(f"直せませんでした（{why}）: 元の文が {n} か所あります（1か所のはず）。\n"
                             f"ウェブ版の書き方が変わったので、tools/sync_web.py の PATCHES を直してください。\n元の文: {old[:200]}")
        html = html.replace(old, new)
        print("  直した:", why)
    # 外から読み込むものが残っていないか（ネット対戦のサーバーと、Safari で開くページはよい）
    left = sorted(set(re.findall(r"https?://[^\s\"'`)<>]+", html)))
    ok = (SITE, "https://ows-server-", "http://www.w3.org/")
    bad = [u for u in left if not u.startswith(ok)]
    loads = [u for u in bad if re.search(r'(src|href)="' + re.escape(u), html)]
    if loads:
        raise SystemExit("まだ外から読み込んでいるものがあります:\n  " + "\n  ".join(loads))
    return html


def used_chars(html):
    """ゲームで使う文字（字体を減らすときに残す文字）"""
    chars = set(html)
    for m in re.finditer(r"\\u([0-9a-fA-F]{4})", html):  # JavaScript の 閉 のような書き方も文字に直す
        chars.add(chr(int(m.group(1), 16)))
    chars |= {chr(c) for c in range(0x20, 0x7F)}         # 英数字と記号
    chars |= {chr(c) for c in range(0xA0, 0x100)}        # ä ö ü など（軍の名前に使う）
    chars |= {chr(c) for c in range(0x3000, 0x3100)}     # ひらがな・カタカナ・句読点（ネット対戦の名前に使われる）
    chars |= {chr(c) for c in range(0xFF01, 0xFF5F)}     # 全角の英数字と記号
    return "".join(sorted(c for c in chars if c >= " " or c in "\t"))


def build_fonts(html, out):
    from fontTools import subset
    from fontTools.ttLib import TTFont
    text = used_chars(html)
    os.makedirs(out, exist_ok=True)
    css = ["/* ゲームで使う字体（tools/sync_web.py が作る。手で直さない）。どれも SIL Open Font License（同じフォルダの OFL-*.txt） */"]
    for family, weight, src, dst in FONTS:
        ttf = cached(GF + urllib.request.quote(src), "fonts/" + src)
        f = TTFont(ttf)
        opts = subset.Options()
        opts.layout_features = ["*"]      # 字詰めなどの決まりは全部残す
        opts.hinting = False              # iPhone では使わない
        opts.flavor = "woff2"
        opts.name_IDs = ["*"]
        s = subset.Subsetter(options=opts)
        s.populate(text=text)
        s.subset(f)
        f.flavor = "woff2"
        f.save(os.path.join(out, dst))
        size = os.path.getsize(os.path.join(out, dst))
        print(f"  字体: {family} {weight} → {dst}（{size // 1024} KB。元は {os.path.getsize(ttf) // 1024 // 1024} MB）")
        css.append(f'@font-face {{ font-family: "{family}"; font-style: normal; font-weight: {weight}; font-display: swap; '
                   f'src: url("{dst}") format("woff2"); }}')
    for folder, name in LICENSES.items():
        shutil.copyfile(cached(GF + folder + "/OFL.txt", f"fonts/{folder}/OFL.txt"), os.path.join(out, name))
    with open(os.path.join(out, "fonts.css"), "w", encoding="utf-8", newline="\n") as fp:
        fp.write("\n".join(css) + "\n")
    return len(text)


def build_vendor(out):
    os.makedirs(out, exist_ok=True)
    for pkg, fn in (("react", "react.production.min.js"), ("react-dom", "react-dom.production.min.js")):
        url = f"https://cdn.jsdelivr.net/npm/{pkg}@{REACT_VERSION}/umd/{fn}"
        shutil.copyfile(cached(url, f"vendor/{REACT_VERSION}/{fn}"), os.path.join(out, fn))
    shutil.copyfile(cached(f"https://cdn.jsdelivr.net/npm/react@{REACT_VERSION}/LICENSE", f"vendor/{REACT_VERSION}/LICENSE"),
                    os.path.join(out, "LICENSE-react.txt"))
    print(f"  React {REACT_VERSION}（MIT License）")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="ゲームの中身（www/）をウェブ版から作り直す")
    ap.add_argument("--src", help="手元のフォルダから作る（指定しなければ GitHub の OWS の最新）")
    a = ap.parse_args()

    src = {}
    if a.src:
        for fn in FILES:
            src[fn] = open(os.path.join(a.src, fn), "rb").read()
        info = {"from": os.path.abspath(a.src)}
        print("元:", info["from"])
    else:
        sha = latest_commit()
        for fn in FILES:
            src[fn] = fetch(f"https://raw.githubusercontent.com/{REPO}/{sha}/{fn}")
        info = {"repo": REPO, "commit": sha, "commitDate": commit_date(sha)}
        print(f"元: {REPO} の {sha[:7]}（{info['commitDate'] or '日時不明'}）")

    html = src["index.html"].decode("utf-8")
    new = patch(html)

    tmp = WWW + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    with open(os.path.join(tmp, "index.html"), "w", encoding="utf-8", newline="") as f:
        f.write(new)
    for fn in FILES:
        if fn != "index.html":
            with open(os.path.join(tmp, fn), "wb") as f:
                f.write(src[fn])
    n = build_fonts(html, os.path.join(tmp, "fonts"))
    print(f"  字体に残した文字: {n} 字")
    build_vendor(os.path.join(tmp, "vendor"))
    info.update({"files": {fn: hashlib.sha256(src[fn]).hexdigest()[:16] for fn in FILES},
                 "react": REACT_VERSION, "made": time.strftime("%Y-%m-%d %H:%M")})
    with open(os.path.join(tmp, "source.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
        f.write("\n")
    shutil.rmtree(WWW, ignore_errors=True)
    os.replace(tmp, WWW)
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(WWW) for f in fs)
    print(f"www/ を作り直しました（全部で {total // 1024} KB）")


if __name__ == "__main__":
    main()
