# オープンワールド将棋（iPhone アプリ）

作者は Dogu（個人開発。ゲームの中では「yoshi」）。ブラウザのゲーム「オープンワールド将棋」（英語名 Open World Chess。
https://openworldshogi.com/ ）を、Capacitor で iPhone・iPad のアプリに包んだもの。Mac は無いので、GitHub の Mac で作って
App Store Connect に上げる（やり方はアルゴリズムチェッカー・To Do集中時計と同じ）。

- バンドル ID: `com.yoshihama.openworldshogi`（チーム ID 42U2S5J3MT）
- ホーム画面の名前: 「OW将棋」（「オープンワールド将棋」だと長くて「オープンワー…」と切れるため。`tools/build_ios.sh` の `DISPLAY_NAME`）
- App Store の名前: 「オープンワールド将棋」（`appstore/listing/*.json` の `name`）
- 版: `VERSION`（App Store の版と同じにする）。ビルド番号は GitHub の実行番号

## 中身

```
www/                  アプリに入るゲーム。tools/sync_web.py がウェブ版から作る（手で直さない）
  index.html          ウェブ版の index.html を、アプリ用に少し直したもの（下の「ウェブ版との違い」）
  fonts/              字体（Google Fonts から読んでいたもの。ゲームで使う文字だけに減らした woff2 と、ライセンスの文）
  vendor/             React 18.3.1（jsDelivr から読んでいたもの）
  source.json         どのウェブ版から作ったか（OWS のコミット）
tools/sync_web.py     ウェブ版（GitHub の oohare4480-glitch/OWS の main）から www/ を作り直す
tools/make_icon.py    アイコン（黄楊の「王」の駒を、色とりどりの敵の駒＝将棋とチェスが囲む絵。駒の形・字体・木目はゲームと同じ）と、起動画面の無地の絵を作る
tools/build_ios.sh    GitHub の Mac で iPhone アプリを作って App Store Connect に上げる
.github/workflows/ios.yml  上を GitHub Actions で動かす（手で動かす）
tools/ios.py          Windows から上を動かして待つ。Apple への ID の登録、Secrets、TestFlight のグループも
tools/asc.py          App Store の掲載（説明文・スクショ・年齢制限・価格・配る国・審査の連絡先）を API で入れる
tools/make_shots.py   App Store のスクショを作る（www/ のゲームを Chromium で開いて撮る）
appstore/             アイコン・起動画面・説明文（listing/ja.json・en-US.json）・審査へのメモ
```

ゲームのサーバー（ネット対戦）は別のリポジトリ `oohare4480-glitch/ows-server`（Render.com で動いている）。アプリもウェブ版と同じサーバーにつなぐ。

## ウェブ版との違い（tools/sync_web.py の PATCHES）

電波がなくても AI 対戦・観戦ができるように、ゲームが外から読み込んでいたものをアプリの中に入れた。

1. 字体（Shippori Mincho B1・Playfair Display・Yuji Syuku）を Google Fonts ではなく `www/fonts/` から読む
2. React を jsDelivr ではなく `www/vendor/` から読む
3. 利用規約・プライバシーポリシーのリンクは openworldshogi.com のページを Safari で開く（アプリの中にはそのページが無いため）

ウェブ版を直したら `python tools/sync_web.py` で取り込み、`VERSION` を上げて作り直す。
ウェブ版の書き方が変わって直しが当たらなくなると、sync_web.py が止まって教えてくれる。

## 出し方

```bash
python tools/sync_web.py               # ウェブ版の最新を取り込む（必要なときだけ）
git push
python tools/ios.py --run upload --intel  # GitHub の Mac で作って上げる（10分ほど。Apple のチップの Mac は混んでいて始まらないことが多い）
python tools/ios.py --status --wait
python tools/ios.py --builds           # App Store Connect に届いたビルドと TestFlight の状態
python tools/asc.py --apply            # 説明文・カテゴリ・年齢制限・価格・配る国
python tools/make_shots.py && python tools/asc.py --shots
python tools/asc.py --build <番号>
python tools/asc.py --review <電話番号> # 審査の連絡先（番号はどこにも書き残さない）
python tools/asc.py --check
python tools/asc.py --submit           # 審査に出す（本人の了承を得てから）
```

Apple の API キーは、アルゴリズムチェッカーと同じもの（~/.asc。管理者のキー）。`python tools/ios.py --secrets` で
このリポジトリの GitHub の Secrets に入れる。**Claude は ~/.asc の中を読まない。**

App Store Connect の「アプリの記録」は API では作れないので、ブラウザで作った（新規アプリ → iOS・名前・日本語・
バンドル ID・SKU `openworldshogi`・アクセス制限なし）。「App のプライバシー」もブラウザでしか答えられない。

## 状況（2026-12-22）

- アプリの記録: 「オープンワールド将棋」（Apple ID 6848202033）。版 1.0.0（ビルド 4）を 2026-12-17 10:31 に審査に出し、
  通って公開された（READY_FOR_SALE）
- **1.0.1**（2026-12-21。**ビルド 8 を 2026-12-21 18:01 に本人の了承を得て審査に出した**（WAITING_FOR_REVIEW。通るとそのまま公開）。
  スクショは ×32 のボタンが写ったものに撮り直して入れ直した）: 本人の案で、倍速を「×1 行軍・×4 進軍・×16 進撃・×32 特攻」
  （英語 march・advance・charge・kamikaze）にし、×32 を足した。配置した駒は ×4 で10秒・×16 で1秒・×32 で0.5秒ごとに1割減る。
  配置した駒が尽きても倍速は止まらず、王一人で暴走できる（持ち駒を速く集める・特攻する）。倍速の4つのボタンは十字キーと同じ幅（146）。
  敵の AI には性格（慎重・冷静・勇猛・狂暴）を付け、×32 の特攻と王一人での暴走に個体差を出した（観戦で軍を選ぶと性格が出る）。
  どれもウェブ版（OWS の 3dcc587・2a0ac51・42510ed・018d115）で直し、openworldshogi.com にも出した。
  ネット対戦のサーバー（ows-server の a2d84c0）も同じ決まりにした（×32 を受け付け、王一人でも倍速のまま。Render に出してある）。
  TestFlight のビルド 6 を見て本人が「特攻しかしない軍同士がずっともつれている」と気づいた。隣り合った敵の駒どうしが
  互いのマスへ同時に進むと、すり抜けて入れ替わるだけだったため（×32 の王どうしが隣で入れ替わり続けていた）。
  王一人で暴走中の AI は、王の利きにいる敵の王を取るようにした（OWS 02097b7・41d0658）。観戦でいちばん長いもつれは315秒→7.5秒。
  一度「すれ違いは正面衝突（一方が踏み負ける）」にもしてビルド 7 で配ったが、本人が「すれ違いは相打ちちゃうで」と言い、
  すれ違いは今までどおりすり抜けるに戻した（ows-server は a581dc0 を e324632 で戻したので、a2d84c0 と同じ）。ビルド 8 が戻した版
  説明文の倍速の行と「この版の新機能」（`whatsNew`）は `appstore/listing/` に入れてある
- 1.0.1 は 2026-12-22 の朝までに審査を通って公開された（READY_FOR_SALE）
- **1.0.2**（2026-12-22。**ビルド 9 を 11:41 に本人の了承（「全て出して」）を得て審査に出した**。WAITING_FOR_REVIEW。TestFlight にも入っている）:
  本人が「AI軍が右往左往してる。近くに敵がいすぎて」と気づいた。原因は3つ。王一人で走る軍が残骸を軍の真ん中から探していて、
  王が残骸の上を通らずに近くの残骸のあいだを行ったり来たりしていた（引き返し 35%→2%）。近くに敵が何人もいると狙う王が一歩ごとに入れ替わっていた
  （はっきり近い王が出ない限り狙いを変えない `aiPickFoe`）。敵がほぼ斜めにいると向きを左右に振っていた。ウェブ版（OWS 4fb0f1f）で直し、openworldshogi.com にも出した。
  ネット対戦のサーバー（ows-server）の AI には王一人の暴走がないので、直していない。説明文の「この版の新機能」も 1.0.2 用にした
- **このリポジトリは 2026-12-21 に公開（public）にした**（本人の了承済み）。非公開のままだと GitHub の Mac の無料の時間を使い切っていて、
  #5 が「recent account payments have failed or your spending limit needs to be increased」で始まらなかったため。
  公開のリポジトリなら GitHub の Mac は無料。公開の前に履歴を調べ、鍵・住所・名前などが入っていないことを確かめた
  （入っているのはチーム ID と、例として書いた電話番号の形だけ）。Apple の鍵は Secrets にあり、公開しても見えない
- このPCでの作業場所: ウェブ版は `C:\Users\oohar\Downloads\OWS`、サーバーは `C:\Users\oohar\Downloads\ows-server`（どちらも GitHub から取ったもの）。
  サーバーの `game.js` は本来 `build server game.js` でウェブ版から作るが、今のウェブ版から作ると、サーバーがまだ対応していない
  ほかの変更まで入ってしまうので、1.0.1 では倍速の決まりだけを手で直した（`build server game.js` の中も同じに直した）。
  本物のサーバーで確かめるときは、自分だけの部屋を作って倍速を送り、駒が減って王一人でも ×32 のまま動くかを見た
- 説明文（日本語・英語）・カテゴリ（ゲーム／ボード・ストラテジー）・年齢制限（すべて「なし」）・無料・配る国（中国本土をのぞく174）・
  スクショ（iPhone 6.9インチと iPad 13インチを4枚ずつ、日本語と英語）は `asc.py` で入れた
- 「App のプライバシー」は「データの収集なし」で、本人の了承を得て公開した（2026-12-17）
- GitHub の Mac: 2026-12-16 は Apple のチップの Mac（macos-26）が混んでいて、#1・#2 とも15分待っても始まらずに
  打ち切られた（「The job was not acquired by Runner of type hosted even after multiple attempts」）。
  #3 は `--intel`（macos-26-intel、Xcode 26.6）ですぐに始まり、5分で署名して上げられた（ビルド 3。署名は Apple Distribution、
  get-task-allow は false）。Apple から「2027年4月からは iOS 27 の SDK（Xcode 27）で作ったものしか上げられない」と注意が出ている
- TestFlight: 内部テストのグループ「自分のテスト」（すべてのビルドを自動で配る）を作り、アカウントの持ち主を入れた（`ios.py --testflight`）。
  ビルド 3 は「テスト中」で、Apple から本人の Apple ID に招待のメールが出た（テスターの状態は INVITED）
- 2026-12-17 にアイコンを作り直し（`tools/make_icon.py`）、ビルド 4 として上げた（Intel の Mac で6分）。
  ビルド 4 を版 1.0.0 に付け直した（`asc.py --build 4`）。TestFlight の「自分のテスト」にも入っている
- 審査の連絡先は `--review --from-other-apps` で To Do集中時計 1.2 と同じもの（本人）を写した。審査へのメモには、
  ネット対戦のサーバー（Render の無料の枠）は使われていないと眠るので、最初の接続に1分ほどかかると書いた（2026-12-17 に測ると28秒）
- EU のトレーダー申告（デジタルサービス法）: 2026-12-17 に本人が「トレーダーではない」に決め、ビジネスのページで申告した
  （アカウント全体。住所などは公開されない。EU のページには「EU の消費者保護の決まりは当てはまらない」と出る）。
  そのあと3つのアプリとも、EU の27か国が「トレーダーの申告なし」でなくなった（To Do集中時計はすぐ EU でも配信中に）。
  アプリごとの状態は「アプリのコンプライアンス」のページ（distribution/compliance）で見られる
- 次の版を出すとき: `VERSION` を上げる → `ios.py --run upload --intel` → `asc.py --apply`（新しい版を作る）→ `--build` → `--review` → `--check` → `--submit`

### 決めたこと（本人に確かめたいこと）

- 年齢制限の「ユーザー生成コンテンツ」は「なし」にした。ネット対戦で他の人の軍の名前（10文字まで。サーバーが不適切な語を伏せ字にする）
  は見えるが、チャットは無いため。審査で聞かれたら「あり」に変える
- 「データの収集なし」: ネット対戦の名前はサーバーのメモリに対戦中だけ置かれ、保存されない（ウェブ版のプライバシーポリシーと同じ）
- ウェブ版のプライバシーポリシー（openworldshogi.com/privacy.html）は「localStorage を使っていない」と書いてあるが、
  実際は表示の言語（`owsLang`）を保存している。また「GitHub Pages・jsDelivr」の記述はアプリには当たらない。直すならウェブ版（OWS）で
- 著作権の表示は「2026 yoshi」（ゲームの中の「Created by yoshi」に合わせた）

## 書き方の約束

- コメントや説明は日本語で、専門用語を避けたやさしい言い方にする（アルゴリズムチェッカーと同じ）。
- ゲームそのもの（遊び方・見た目）は、ウェブ版（OWS）で直す。このリポジトリでは www/ を手で直さない。
