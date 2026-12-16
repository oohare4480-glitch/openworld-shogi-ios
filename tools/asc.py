# オープンワールド将棋の App Store の掲載情報を、App Store Connect の API で入れる。
#   python tools/asc.py                    … 今の状態を見るだけ（何も変えない）
#   python tools/asc.py --apply            … appstore/listing/*.json の文章、カテゴリ（ゲーム：ボード・ストラテジー）、
#                                            年齢制限、著作権、価格（無料）、配る国（中国本土をのぞく）を入れる。
#                                            版は VERSION に合わせる（2回目からの更新では、その版を新しく作り、「新機能」も入れる）
#   python tools/asc.py --shots            … build/appstore-shots/ のスクショを入れ直す（tools/make_shots.py で作る）
#   python tools/asc.py --build 3          … 審査に出す版に、そのビルドを付ける
#   python tools/asc.py --review 電話番号  … 審査担当への連絡先とメモを入れる（電話番号は Apple にだけ見える。どこにも書き残さない）
#   python tools/asc.py --review           … 番号なしなら、前の版の連絡先を引き継いで、メモだけ新しくする
#   python tools/asc.py --review --from-other-apps … 同じチームのほかのアプリ（アルゴリズムチェッカーなど）に入っている
#                                       連絡先を写す（本人が「同じ番号でいい」と言ったときだけ。番号は画面にも出さない）
#   python tools/asc.py --check            … 審査に出せるか確かめる（下書きの提出に入れてみるだけ。出さない）
#   python tools/asc.py --submit           … 審査に出す。**本人の了承を得てから**
# 鍵は tools/ios.py と同じ（~/.asc。画面には出さない）。
# 「App のプライバシー」（データを集めるかどうか）と「デジタルサービス法」（EU）は API がないので、
# App Store Connect の画面で入れる。
# アルゴリズムチェッカーの tools/asc_listing.py を、このアプリ用に直したもの。
import hashlib, json, os, sys, time, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ios as t

ROOT = t.ROOT
LISTING = os.path.join(ROOT, "appstore", "listing")
SHOTS = os.path.join(ROOT, "build", "appstore-shots")
REVIEW_NOTES = open(os.path.join(ROOT, "appstore", "review_notes.txt"), encoding="utf-8").read().strip()
SITE = "https://openworldshogi.com/"
PRIVACY_URL = SITE + "privacy.html"   # ウェブ版のプライバシーポリシー（問い合わせ先も載っている）
SUPPORT_URL = SITE
MARKETING_URL = SITE
COPYRIGHT = "2026 yoshi"
# カテゴリ：ゲーム（その中の「ボード」と「ストラテジー」）
CATEGORY = "GAMES"
SUBCATEGORIES = ("GAMES_BOARD", "GAMES_STRATEGY")
# 中国本土は、ゲームを配るのに政府の許可（版号）が要るので外す
SKIP_TERRITORIES = {"CHN"}
# スクショの置き場所（画面の大きさ）。ファイル名の頭で分ける
#   iphone_* … 6.9インチ（1320×2868）  ipad_* … 13インチ iPad（2064×2752）
SHOT_TYPES = {"iphone": "APP_IPHONE_67", "ipad": "APP_IPAD_PRO_3GEN_129"}
LIMITS = {"name": 30, "subtitle": 30, "keywords": 100, "promotionalText": 170, "description": 4000, "whatsNew": 4000}


def req(method, path, body=None, base=t.API):
    return t.asc_req(method, path, body, base)


def call(method, path, body=None, base=t.API):
    st, d = req(method, path, body, base)
    if st >= 300:
        raise SystemExit(f"NG {method} {path.split('?')[0]} → {st}\n" + json.dumps(d, ensure_ascii=False, indent=1)[:2500])
    return d


def get(path):
    return call("GET", path)


def status(path, base=t.API):
    """あるかどうかだけ見る（404 ならまだ作っていない）"""
    st, d = req("GET", path, None, base)
    return st, (d if st == 200 else {})


def listing():
    out = {}
    for f in sorted(os.listdir(LISTING)):
        if f.endswith(".json"):
            tx = json.load(open(os.path.join(LISTING, f), encoding="utf-8"))
            for k, limit in LIMITS.items():
                if len(tx.get(k) or "") > limit:
                    raise SystemExit(f"{f} の {k} が長すぎます（{len(tx[k])} 文字。{limit} 文字まで）")
            out[f[:-5]] = tx
    return out


def app_version():
    return open(os.path.join(ROOT, "VERSION"), encoding="utf-8").read().strip()


# 版の状態。READY_FOR_REVIEW は、下書きの提出に入れたあと（--check のあと）で、まだ審査には出ていない
OPEN = ("PREPARE_FOR_SUBMISSION", "READY_FOR_REVIEW", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED", "INVALID_BINARY")
LIVE = ("READY_FOR_SALE", "READY_FOR_DISTRIBUTION", "REPLACED_WITH_NEW_VERSION", "REMOVED_FROM_SALE", "DEVELOPER_REMOVED_FROM_SALE")


def versions():
    return get(f"apps/{APP['id']}/appStoreVersions?filter[platform]=IOS&limit=10")["data"]


def version(create=False):
    """審査に出す前の版（まだ出していないもの）。create なら、なければ VERSION の版で新しく作る（2回目からの更新）"""
    vs = versions()
    open_ = [v for v in vs if v["attributes"]["appStoreState"] in OPEN]
    if open_:
        return open_[0]
    busy = [v for v in vs if v["attributes"]["appStoreState"] not in LIVE]
    if busy:
        b = busy[0]["attributes"]
        raise SystemExit(f"{b['versionString']} がまだ審査待ちか審査中です（{b['appStoreState']}）。公開されるまで、次の版は作れません")
    if not create:
        raise SystemExit("出せる版（提出準備中）がありません。先に --apply で新しい版を作ってください")
    want = app_version()
    v = call("POST", "appStoreVersions", {"data": {"type": "appStoreVersions",
             "attributes": {"platform": "IOS", "versionString": want, "copyright": COPYRIGHT},
             "relationships": {"app": {"data": {"type": "apps", "id": APP["id"]}}}}})["data"]
    print("新しい版を作りました:", want)
    return v


def is_update(v):
    """前に公開した版があるか（あれば、この版は更新で「新機能」の文が要る。初めての版には入れられない）"""
    return any(x["attributes"]["appStoreState"] in LIVE for x in versions() if x["id"] != v["id"])


def app_info():
    infos = get(f"apps/{APP['id']}/appInfos")["data"]
    return [i for i in infos if i["attributes"]["state"] not in ("READY_FOR_DISTRIBUTION", "REPLACED_WITH_NEW_INFO")][0]


BOOLS = {"advertising", "gambling", "healthOrWellnessTopics", "lootBox", "messagingAndChat", "parentalControls",
         "ageAssurance", "socialMedia", "socialMediaAgeRestricted", "sharedLocation", "datingAndRelationships",
         "unrestrictedWebAccess", "userGeneratedContent"}


def apply():
    texts = listing()
    v = version(create=True)
    update = is_update(v)
    want = app_version()
    attrs = {"copyright": COPYRIGHT}
    if v["attributes"]["versionString"] != want:
        attrs["versionString"] = want  # アプリの版（ビルドの CFBundleShortVersionString）と同じにする必要がある
    call("PATCH", f"appStoreVersions/{v['id']}", {"data": {"type": "appStoreVersions", "id": v["id"], "attributes": attrs}})
    print("版:", want, "著作権:", COPYRIGHT)

    # 版ごとの文章（説明・キーワード・宣伝文・サポートURL）
    have = {l["attributes"]["locale"]: l for l in get(f"appStoreVersions/{v['id']}/appStoreVersionLocalizations")["data"]}
    for loc, tx in texts.items():
        a = {"description": tx["description"], "keywords": tx["keywords"], "promotionalText": tx["promotionalText"],
             "supportUrl": SUPPORT_URL, "marketingUrl": MARKETING_URL}
        if update:
            a["whatsNew"] = tx["whatsNew"]
        if loc in have:
            call("PATCH", f"appStoreVersionLocalizations/{have[loc]['id']}",
                 {"data": {"type": "appStoreVersionLocalizations", "id": have[loc]["id"], "attributes": a}})
        else:
            call("POST", "appStoreVersionLocalizations", {"data": {"type": "appStoreVersionLocalizations",
                 "attributes": {"locale": loc, **a},
                 "relationships": {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": v["id"]}}}}})
        print("説明文:", loc, len(tx["description"]), "文字", f"／新機能 {len(tx['whatsNew'])} 文字" if update else "")

    # アプリ全体の情報（名前・サブタイトル・プライバシーポリシー）、カテゴリ、年齢制限
    info = app_info()
    have = {l["attributes"]["locale"]: l for l in get(f"appInfos/{info['id']}/appInfoLocalizations")["data"]}
    for loc, tx in texts.items():
        a = {"subtitle": tx["subtitle"], "privacyPolicyUrl": PRIVACY_URL}
        if loc in have:
            if have[loc]["attributes"].get("name") != tx["name"]:
                a["name"] = tx["name"]
            call("PATCH", f"appInfoLocalizations/{have[loc]['id']}",
                 {"data": {"type": "appInfoLocalizations", "id": have[loc]["id"], "attributes": a}})
        else:
            call("POST", "appInfoLocalizations", {"data": {"type": "appInfoLocalizations",
                 "attributes": {"locale": loc, "name": tx["name"], **a},
                 "relationships": {"appInfo": {"data": {"type": "appInfos", "id": info["id"]}}}}})
        print("アプリ情報:", loc, tx["name"], "／", tx["subtitle"])
    call("PATCH", f"appInfos/{info['id']}", {"data": {"type": "appInfos", "id": info["id"], "relationships": {
        "primaryCategory": {"data": {"type": "appCategories", "id": CATEGORY}},
        "primarySubcategoryOne": {"data": {"type": "appCategories", "id": SUBCATEGORIES[0]}},
        "primarySubcategoryTwo": {"data": {"type": "appCategories", "id": SUBCATEGORIES[1]}}}}})
    print("カテゴリ:", CATEGORY, *SUBCATEGORIES)
    # 年齢制限の質問：暴力・性的な内容・ギャンブル・広告・チャットなどは、どれも「なし」
    # （駒を取り合う盤上の戦いで、血や暴力の絵は無い。ネット対戦の名前は10文字までで、サーバーが不適切な語を伏せる。チャットは無い）
    age = get(f"appInfos/{info['id']}/ageRatingDeclaration")["data"]
    a = {}
    for k, val in age["attributes"].items():
        if k in ("kidsAgeBand", "ageRatingOverride", "ageRatingOverrideV2", "koreaAgeRatingOverride",
                 "gracRatingClassificationNumber", "developerAgeRatingInfoUrl"):
            continue
        a[k] = False if k in BOOLS else "NONE"
    call("PATCH", f"ageRatingDeclarations/{age['id']}", {"data": {"type": "ageRatingDeclarations", "id": age["id"], "attributes": a}})
    print("年齢制限: すべて「なし」", len(a), "問")
    # 第三者のコンテンツ：使っていない（字体と React は、配ってよいライセンスのもの）
    call("PATCH", f"apps/{APP['id']}", {"data": {"type": "apps", "id": APP["id"],
         "attributes": {"contentRightsDeclaration": "DOES_NOT_USE_THIRD_PARTY_CONTENT"}}})
    print("第三者のコンテンツ: 使っていない")

    # 価格：無料
    st, cur = status(f"appPriceSchedules/{APP['id']}/manualPrices")
    if st == 404 or not cur.get("data"):
        pts = get(f"apps/{APP['id']}/appPricePoints?filter[territory]=JPN&limit=200")["data"]
        free = [p for p in pts if float(p["attributes"]["customerPrice"]) == 0]
        call("POST", "appPriceSchedules", {"data": {"type": "appPriceSchedules", "relationships": {
            "app": {"data": {"type": "apps", "id": APP["id"]}},
            "baseTerritory": {"data": {"type": "territories", "id": "JPN"}},
            "manualPrices": {"data": [{"type": "appPrices", "id": "${free}"}]}}},
            "included": [{"type": "appPrices", "id": "${free}", "attributes": {"startDate": None},
                          "relationships": {"appPricePoint": {"data": {"type": "appPricePoints", "id": free[0]["id"]}}}}]})
    print("価格: 無料")

    # 配る国
    terr = [x["id"] for x in get("territories?limit=200")["data"]]
    skip = SKIP_TERRITORIES
    st, _ = status(f"apps/{APP['id']}/appAvailabilityV2")
    if st == 404:
        inc = [{"type": "territoryAvailabilities", "id": "${" + c + "}",
                "attributes": {"available": c not in skip, "releaseDate": None, "preOrderEnabled": False},
                "relationships": {"territory": {"data": {"type": "territories", "id": c}}}} for c in terr]
        call("POST", "appAvailabilities", {"data": {"type": "appAvailabilities", "attributes": {"availableInNewTerritories": True},
             "relationships": {"app": {"data": {"type": "apps", "id": APP["id"]}},
                               "territoryAvailabilities": {"data": [{"type": i["type"], "id": i["id"]} for i in inc]}}},
             "included": inc}, base="https://api.appstoreconnect.apple.com/v2/")
    else:
        av = get(f"apps/{APP['id']}/appAvailabilityV2")["data"]
        tas = call("GET", f"appAvailabilities/{av['id']}/territoryAvailabilities?limit=200&include=territory",
                   base="https://api.appstoreconnect.apple.com/v2/")["data"]
        for ta in tas:
            c = ta["relationships"]["territory"]["data"]["id"]
            if ta["attributes"]["available"] != (c not in skip):
                call("PATCH", f"territoryAvailabilities/{ta['id']}", {"data": {"type": "territoryAvailabilities", "id": ta["id"],
                     "attributes": {"available": c not in skip}}})
    print("配る国:", len(terr) - len(skip & set(terr)), "/", len(terr), "（外した国:", ", ".join(sorted(skip & set(terr))), "）")


def shots():
    v = version()
    locs = {l["attributes"]["locale"]: l for l in get(f"appStoreVersions/{v['id']}/appStoreVersionLocalizations")["data"]}
    for loc_name, loc in locs.items():
        sets = {s["attributes"]["screenshotDisplayType"]: s for s in get(f"appStoreVersionLocalizations/{loc['id']}/appScreenshotSets")["data"]}
        lang = "ja" if loc_name.startswith("ja") else "en"
        for kind, typ in SHOT_TYPES.items():
            files = sorted(f for f in os.listdir(SHOTS) if f.startswith(f"{kind}_{lang}_") and f.endswith(".png"))
            if not files:
                raise SystemExit(f"{SHOTS} に {kind}_{lang}_*.png がありません。先に python tools/make_shots.py を動かしてください")
            if typ in sets:  # 前に入れたものは消して入れ直す
                for old in get(f"appScreenshotSets/{sets[typ]['id']}/appScreenshots?limit=50")["data"]:
                    call("DELETE", f"appScreenshots/{old['id']}")
                sid = sets[typ]["id"]
            else:
                sid = call("POST", "appScreenshotSets", {"data": {"type": "appScreenshotSets", "attributes": {"screenshotDisplayType": typ},
                           "relationships": {"appStoreVersionLocalization": {"data": {"type": "appStoreVersionLocalizations", "id": loc["id"]}}}}})["data"]["id"]
            for f in files:
                data = open(os.path.join(SHOTS, f), "rb").read()
                r = call("POST", "appScreenshots", {"data": {"type": "appScreenshots", "attributes": {"fileName": f, "fileSize": len(data)},
                         "relationships": {"appScreenshotSet": {"data": {"type": "appScreenshotSets", "id": sid}}}}})["data"]
                for op in r["attributes"]["uploadOperations"]:
                    part = data[op["offset"]:op["offset"] + op["length"]]
                    st, raw, _ = t.http(op["method"], op["url"], {h["name"]: h["value"] for h in op.get("requestHeaders", [])}, part)
                    if st >= 300:
                        raise SystemExit(f"スクショの送信に失敗: {f} → {st} {raw[:300]!r}")
                call("PATCH", f"appScreenshots/{r['id']}", {"data": {"type": "appScreenshots", "id": r["id"],
                     "attributes": {"uploaded": True, "sourceFileChecksum": hashlib.md5(data).hexdigest()}}})
                print("スクショ:", loc_name, typ, f, flush=True)
    # 届いた絵の処理が終わるまで待つ
    for _ in range(40):
        states = []
        for loc in locs.values():
            for s in get(f"appStoreVersionLocalizations/{loc['id']}/appScreenshotSets")["data"]:
                for sc in get(f"appScreenshotSets/{s['id']}/appScreenshots?limit=50")["data"]:
                    states.append((sc["attributes"]["fileName"], (sc["attributes"].get("assetDeliveryState") or {}).get("state")))
        if all(s == "COMPLETE" for _, s in states):
            print("スクショの処理が終わりました:", len(states), "枚")
            return
        if any(s == "FAILED" for _, s in states):
            raise SystemExit(f"スクショが受け付けられませんでした: {states}")
        time.sleep(5)
    print("まだ処理中:", states)


def attach_build(num):
    v = version()
    q = {"filter[app]": APP["id"], "filter[version]": str(num), "filter[preReleaseVersion.version]": v["attributes"]["versionString"]}
    bs = get("builds?" + urllib.parse.urlencode(q))["data"]
    if not bs:
        raise SystemExit(f"ビルド {num}（版 {v['attributes']['versionString']}）が見つかりません")
    if bs[0]["attributes"]["processingState"] != "VALID":
        raise SystemExit(f"ビルド {num} はまだ使えません（{bs[0]['attributes']['processingState']}）")
    call("PATCH", f"appStoreVersions/{v['id']}/relationships/build", {"data": {"type": "builds", "id": bs[0]["id"]}})
    print("ビルドを付けました:", v["attributes"]["versionString"], num)


def intl_phone(p):
    """090-1234-5678 のような国内の書き方を、Apple の求める +81 90 1234 5678 の形にする"""
    d = "".join(ch for ch in p if ch.isdigit() or ch == "+")
    if d.startswith("+"):
        return d
    if d.startswith("0"):
        d = d[1:]
    if d.startswith("81") and len(d) > 10:
        d = d[2:]
    return "+81 " + d


CONTACT = ("contactFirstName", "contactLastName", "contactEmail", "contactPhone")


def other_apps_contact():
    """同じチームのほかのアプリの、いちばん新しい版の審査の連絡先（番号はここから Apple に写すだけで、どこにも残さない）"""
    for app in get("apps?limit=50")["data"]:
        if app["id"] == APP["id"]:
            continue
        for x in get(f"apps/{app['id']}/appStoreVersions?filter[platform]=IOS&limit=10")["data"]:
            d = status(f"appStoreVersions/{x['id']}/appStoreReviewDetail")[1].get("data")
            if d and d["attributes"].get("contactPhone"):
                print("連絡先を写すもと:", app["attributes"]["name"], x["attributes"]["versionString"])
                return {k: d["attributes"].get(k) for k in CONTACT}
    raise SystemExit("ほかのアプリにも審査の連絡先がありません。電話番号を付けてください")


def review(phone, from_other=False):
    v = version()
    if from_other:
        a = other_apps_contact()
    elif phone:
        holder = [u for u in get("users?limit=50")["data"] if "ACCOUNT_HOLDER" in u["attributes"].get("roles", [])][0]["attributes"]
        a = {"contactFirstName": holder["firstName"], "contactLastName": holder["lastName"], "contactEmail": holder["username"],
             "contactPhone": intl_phone(phone)}
    else:
        # 番号がなければ、この版か前の版に入っている連絡先をそのまま使う（番号はどこにも書き残さない）
        a = None
        for x in [v] + [x for x in versions() if x["id"] != v["id"]]:
            d = status(f"appStoreVersions/{x['id']}/appStoreReviewDetail")[1].get("data")
            if d and d["attributes"].get("contactPhone"):
                a = {k: d["attributes"].get(k) for k in CONTACT}
                break
        if not a:
            raise SystemExit("電話番号を付けてください（例: python tools/asc.py --review 090-1234-5678）。Apple の審査担当にだけ見えます")
    phone = a["contactPhone"]
    a.update({"demoAccountRequired": False, "notes": REVIEW_NOTES})
    cur = get(f"appStoreVersions/{v['id']}/appStoreReviewDetail").get("data")
    if cur:
        call("PATCH", f"appStoreReviewDetails/{cur['id']}", {"data": {"type": "appStoreReviewDetails", "id": cur["id"], "attributes": a}})
    else:
        call("POST", "appStoreReviewDetails", {"data": {"type": "appStoreReviewDetails", "attributes": a,
             "relationships": {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": v["id"]}}}}})
    print("審査の連絡先:", a["contactFirstName"], a["contactLastName"], "/ 電話", (phone or "")[:6] + "…", "/ メモ", len(REVIEW_NOTES), "文字")


def draft():
    """まだ出していない下書きの提出。なければ作る（画面の「審査用に追加」と同じ。これだけでは審査に出ない）"""
    q = urllib.parse.urlencode({"filter[app]": APP["id"], "filter[platform]": "IOS", "filter[state]": "READY_FOR_REVIEW"})
    have = get("reviewSubmissions?" + q)["data"]
    if have:
        return have[0]
    return call("POST", "reviewSubmissions", {"data": {"type": "reviewSubmissions", "attributes": {"platform": "IOS"},
                "relationships": {"app": {"data": {"type": "apps", "id": APP["id"]}}}}})["data"]


def add_item(sub, v):
    """下書きに版を入れる。足りないものがあると断られるので、その理由を返す"""
    items = get(f"reviewSubmissions/{sub['id']}/items?include=appStoreVersion")["data"]
    if any(((it.get("relationships") or {}).get("appStoreVersion", {}).get("data") or {}).get("id") == v["id"] for it in items):
        return []
    st, d = req("POST", "reviewSubmissionItems", {"data": {"type": "reviewSubmissionItems", "relationships": {
        "reviewSubmission": {"data": {"type": "reviewSubmissions", "id": sub["id"]}},
        "appStoreVersion": {"data": {"type": "appStoreVersions", "id": v["id"]}}}}})
    if st < 300:
        return []
    out = []
    for e in d.get("errors", [d]):
        out.append(f"{e.get('title', '')} {e.get('detail', '')}".strip())
        for where, errs in ((e.get("meta") or {}).get("associatedErrors") or {}).items():
            for x in errs:
                out.append(f"  - {where.split('/')[2] if where.count('/') > 2 else where}: {x.get('detail') or x.get('title')}")
    return out


def check():
    v = version()
    errs = add_item(draft(), v)
    if errs:
        print("まだ審査に出せません。足りないもの:")
        print("\n".join(errs))
    else:
        print("審査に出せる状態です（下書きの提出に入りました。まだ出していません）")
    return not errs


def submit():
    v = version()
    sub = draft()
    errs = add_item(sub, v)
    if errs:
        raise SystemExit("審査に出せませんでした。足りないもの:\n" + "\n".join(errs))
    call("PATCH", f"reviewSubmissions/{sub['id']}", {"data": {"type": "reviewSubmissions", "id": sub["id"], "attributes": {"submitted": True}}})
    print("審査に出しました:", v["attributes"]["versionString"])


def show():
    vs = get(f"apps/{APP['id']}/appStoreVersions?filter[platform]=IOS&limit=1")["data"]  # いちばん新しい版
    print("アプリ:", APP["attributes"].get("name"), APP["attributes"].get("bundleId"), "（id", APP["id"], "）")
    if not vs:
        print("版がありません")
        return
    v = vs[0]
    q = urllib.parse.urlencode({"filter[app]": APP["id"], "filter[platform]": "IOS"})
    for r in get("reviewSubmissions?" + q)["data"][:3]:
        print("提出:", r["attributes"].get("state"), (r["attributes"].get("submittedDate") or "")[:16])
    print("版:", v["attributes"]["versionString"], v["attributes"]["appStoreState"], "著作権:", v["attributes"].get("copyright"))
    for l in get(f"appStoreVersions/{v['id']}/appStoreVersionLocalizations")["data"]:
        a = l["attributes"]
        sets = get(f"appStoreVersionLocalizations/{l['id']}/appScreenshotSets")["data"]
        n = {s["attributes"]["screenshotDisplayType"]: len(get(f"appScreenshotSets/{s['id']}/appScreenshots?limit=50")["data"]) for s in sets}
        print(f"  {a['locale']}: 説明 {len(a.get('description') or '')}字 新機能 {len(a.get('whatsNew') or '')}字 "
              f"キーワード {len(a.get('keywords') or '')}字 サポート {bool(a.get('supportUrl'))} スクショ {n}")
    b = get(f"appStoreVersions/{v['id']}/build").get("data")
    print("ビルド:", b["attributes"]["version"] if b else "なし")
    print("審査の連絡先:", "あり" if get(f"appStoreVersions/{v['id']}/appStoreReviewDetail").get("data") else "なし")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    try:
        APP = t.asc_app()
    except t.Err as e:
        raise SystemExit(str(e))
    args = sys.argv[1:]
    if "--apply" in args:
        apply()
    elif "--shots" in args:
        shots()
    elif "--build" in args:
        attach_build(args[args.index("--build") + 1])
    elif "--review" in args:
        i = args.index("--review")
        nxt = args[i + 1] if i + 1 < len(args) and not args[i + 1].startswith("--") else None
        review(nxt, "--from-other-apps" in args)
    elif "--check" in args:
        check()
    elif "--submit" in args:
        submit()
    show()
