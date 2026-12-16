#!/bin/bash
# オープンワールド将棋の iPhone アプリを、GitHub が貸してくれる Mac（GitHub Actions）の上で作り、
# 必要なら App Store Connect（TestFlight）に上げる。Windows では動かない。
#
# アプリの中身は www/（ゲームの画面と動き。tools/sync_web.py がウェブ版から作る）。それを Capacitor で iPhone アプリに包む。
# Xcode のプロジェクト（ios/）は残さず、毎回ここで作り直す。
#
# 使い方:
#   bash tools/build_ios.sh convert … 署名なしでビルドできるかだけ試す（Apple の鍵は要らない）
#   bash tools/build_ios.sh upload  … 上に加えて、署名して中身を確かめ、App Store Connect に上げる
#
# upload のときに要る環境変数（App Store Connect の API キー。GitHub の Secrets から渡す）:
#   ASC_KEY_ID / ASC_ISSUER_ID / ASC_KEY_PATH（.p8 ファイルの場所）
set -euo pipefail

MODE="${1:-convert}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$ROOT/build"       # 作業場所（毎回作り直す）
LOGS="$WORK/logs"        # あとで GitHub からダウンロードできるように、記録はここにまとめる
BUNDLE_ID="com.yoshihama.openworldshogi"
# ホーム画面でアイコンの下に出る名前。「オープンワールド将棋」だと長すぎて「オープンワー…」と切れるので、短くしている
DISPLAY_NAME="OW将棋"
TEAM_ID="42U2S5J3MT"
VERSION="$(tr -d '[:space:]' < "$ROOT/VERSION")"
# ビルド番号は GitHub の実行番号（1回目が 1）。同じ版の中で、上げるたびに増える必要がある
BUILD_NUMBER="${GITHUB_RUN_NUMBER:-0}"
ICON="$ROOT/appstore/app-icon-1024.png"      # App Store 用のアイコン（1024px・透明な部分なし。tools/make_icon.py が作る）
SPLASH="$ROOT/appstore/splash-2732.png"      # 起動した瞬間に出る画面。ゲームの背景と同じ色の無地

case "$MODE" in convert|upload) ;; *) echo "使い方: build_ios.sh convert|upload"; exit 2;; esac
rm -rf "$WORK" "$ROOT/ios"; mkdir -p "$LOGS"
cd "$ROOT"

for F in www/index.html www/fonts/fonts.css www/vendor/react.production.min.js www/vendor/react-dom.production.min.js www/wood-grain.jpeg; do
  [ -s "$F" ] || { echo "$F がありません（python tools/sync_web.py で作ってください）"; exit 1; }
done
# ゲームが外のサイトから部品を読み込んでいないか（電波がなくても AI 対戦ができるように、全部アプリの中に入れている）
if grep -nE '(src|href)="https?://(cdn\.|fonts\.|unpkg)' www/index.html; then
  echo "www/index.html が外のサイトから部品を読み込んでいます（tools/sync_web.py で作り直してください）"; exit 1
fi
[ -s "$ICON" ] || { echo "アイコンがありません: $ICON"; exit 1; }
sips -g pixelWidth -g pixelHeight -g hasAlpha "$ICON" | tee "$LOGS/icon.txt"
grep -q "hasAlpha: no" "$LOGS/icon.txt" || { echo "アイコンに透明な部分（アルファ）があります"; exit 1; }
grep -q "pixelWidth: 1024" "$LOGS/icon.txt" || { echo "アイコンが 1024px ではありません"; exit 1; }
echo "版: ${VERSION}（ビルド番号 ${BUILD_NUMBER}）"
cat www/source.json | tee "$LOGS/web-source.json"

echo "== 1. 使う道具"
xcodebuild -version | tee "$LOGS/xcode-version.txt"
node --version | tee "$LOGS/node-version.txt"

echo "== 2. Capacitor を入れて、iPhone のプロジェクトを作る"
export CAPACITOR_TELEMETRY=false   # Capacitor に使用状況を送らない
npm install --no-audit --no-fund > "$LOGS/npm.log" 2>&1 || { tail -40 "$LOGS/npm.log"; exit 1; }
npx cap telemetry off > /dev/null 2>&1 || true
npx cap add ios > "$LOGS/cap-add.log" 2>&1 || { tail -60 "$LOGS/cap-add.log"; echo "iPhone のプロジェクトを作れませんでした"; exit 1; }
npx cap sync ios > "$LOGS/cap-sync.log" 2>&1 || { tail -60 "$LOGS/cap-sync.log"; echo "画面のファイルを入れられませんでした"; exit 1; }
APPDIR="$ROOT/ios/App/App"
PROJ="$ROOT/ios/App/App.xcodeproj"
[ -d "$PROJ" ] || { echo "プロジェクトができていません（logs/cap-add.log を見てください）"; exit 1; }
# ゲームのファイルが全部アプリの中に入ったか
( cd www && find . -type f ) | sort > "$LOGS/www-files.txt"
while IFS= read -r F; do
  cmp -s "www/$F" "$APPDIR/public/$F" || { echo "www/$F がアプリの中に入っていません"; exit 1; }
done < "$LOGS/www-files.txt"
echo "ゲームのファイル $(wc -l < "$LOGS/www-files.txt" | tr -d ' ') 個が入りました"
cp "$APPDIR/capacitor.config.json" "$LOGS/capacitor.config.json" 2>/dev/null || true

echo "== 3. アイコン・起動画面・名前などをそろえる"
SET="$APPDIR/Assets.xcassets/AppIcon.appiconset"
rm -f "$SET"/*
cp "$ICON" "$SET/app-icon-1024.png"
cat > "$SET/Contents.json" <<'JSON'
{
  "images" : [
    { "filename" : "app-icon-1024.png", "idiom" : "universal", "platform" : "ios", "size" : "1024x1024" }
  ],
  "info" : { "author" : "xcode", "version" : 1 }
}
JSON
# 起動画面は Capacitor の見本の絵が入っているので、ゲームの背景色の無地に差し替える
for F in "$APPDIR"/Assets.xcassets/Splash.imageset/*.png; do cp "$SPLASH" "$F"; done
PL="$APPDIR/Info.plist"
plutil -replace CFBundleDisplayName -string "$DISPLAY_NAME" "$PL"
# ゲームは日本語と英語。アプリがこの2つを持っていると書いておかないと、iPhone の言語が日本語でも、
# アプリの中のページには「英語」と伝わり、ゲームが英語で始まってしまう
plutil -replace CFBundleLocalizations -json '["ja","en"]' "$PL"
# 輸出の決まりの質問（「暗号化を使っているか」）に「使っていない（HTTPS と WSS だけ）」と答えておく
plutil -replace ITSAppUsesNonExemptEncryption -bool NO "$PL"
# ゲームの画面は暗い色なので、上の時計・電池の字を白くする（iPhone が明るい表示の設定でも）
plutil -replace UIViewControllerBasedStatusBarAppearance -bool NO "$PL"
plutil -replace UIStatusBarStyle -string UIStatusBarStyleLightContent "$PL"
# iPhone は縦だけ（ゲームの画面が縦向きに作られているため）。iPad は4つの向き全部（パソコンの横長の画面にも対応しているため）
plutil -replace UISupportedInterfaceOrientations -json '["UIInterfaceOrientationPortrait"]' "$PL"
plutil -replace "UISupportedInterfaceOrientations~ipad" -json '["UIInterfaceOrientationPortrait","UIInterfaceOrientationPortraitUpsideDown","UIInterfaceOrientationLandscapeLeft","UIInterfaceOrientationLandscapeRight"]' "$PL"
# アプリの ID が App Store Connect のものと同じか
grep -q "PRODUCT_BUNDLE_IDENTIFIER = $BUNDLE_ID;" "$PROJ/project.pbxproj" || { echo "アプリの ID が $BUNDLE_ID になっていません"; exit 1; }
grep -o "IPHONEOS_DEPLOYMENT_TARGET = [0-9.]*" "$PROJ/project.pbxproj" | sort -u | tee "$LOGS/deploy-target.txt"
grep -o "TARGETED_DEVICE_FAMILY = [^;]*" "$PROJ/project.pbxproj" | sort -u | tee "$LOGS/device-family.txt"
cp "$PL" "$LOGS/Info.plist"
# あとで中身を確かめられるように、できたプロジェクトを固めておく（ゲームのファイルは除く）
( cd "$ROOT" && zip -qry "$LOGS/ios-project.zip" ios -x "ios/App/App/public/*" )

echo "== 4. ビルドする（archive）"
# ここでは署名しない。署名は 5. の書き出しのときに、Apple のクラウドにある配布用の証明書でする
# （GitHub の Mac は毎回まっさらなので、ここで署名すると毎回新しい開発用の証明書ができてしまう）
ARCHIVE="$WORK/App.xcarchive"
if ! xcodebuild archive -project "$PROJ" -scheme App -configuration Release \
    -destination "generic/platform=iOS" -archivePath "$ARCHIVE" \
    MARKETING_VERSION="$VERSION" CURRENT_PROJECT_VERSION="$BUILD_NUMBER" DEVELOPMENT_TEAM="$TEAM_ID" \
    CODE_SIGNING_ALLOWED=NO > "$LOGS/archive.log" 2>&1; then
  grep -E "error:" "$LOGS/archive.log" | head -40 || true
  tail -60 "$LOGS/archive.log"
  echo "ビルドに失敗しました（logs/archive.log を見てください）"; exit 1
fi
grep -E "\*\* ARCHIVE" "$LOGS/archive.log" || true
APP=$(find "$ARCHIVE/Products/Applications" -maxdepth 1 -name "*.app" -print -quit)
[ -n "$APP" ] || { echo "archive の中にアプリがありません"; exit 1; }
for K in CFBundleIdentifier CFBundleDisplayName CFBundleShortVersionString CFBundleVersion MinimumOSVersion \
         ITSAppUsesNonExemptEncryption UIStatusBarStyle CFBundleLocalizations UIDeviceFamily; do
  echo "  $K = $(/usr/libexec/PlistBuddy -c "Print :$K" "$APP/Info.plist" 2>/dev/null | tr '\n' ' ' || echo '(なし)')"
done | tee "$LOGS/info.txt"
[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APP/Info.plist")" = "$BUNDLE_ID" ] || { echo "アプリの ID が違います"; exit 1; }
[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$APP/Info.plist")" = "$VERSION" ] || { echo "アプリの版が $VERSION になっていません"; exit 1; }
cmp -s www/index.html "$APP/public/index.html" || { echo "できたアプリの中のゲームが www/index.html と違います"; exit 1; }
du -sh "$APP" | tee "$LOGS/app-size.txt"

if [ "$MODE" = "convert" ]; then
  echo "== 署名なしのビルドまでできました（convert）"; exit 0
fi

echo "== 5. 署名して書き出す（Apple のクラウドにある配布用の証明書を使う）"
: "${ASC_KEY_ID:?ASC_KEY_ID がありません（GitHub の Secrets を確かめてください）}"
: "${ASC_ISSUER_ID:?ASC_ISSUER_ID がありません（GitHub の Secrets を確かめてください）}"
: "${ASC_KEY_PATH:?ASC_KEY_PATH がありません}"
[ -s "$ASC_KEY_PATH" ] || { echo "API キーのファイルが空です（Secrets の ASC_KEY_P8 を確かめてください）"; exit 1; }
# 書き出しの設定を作って、xcodebuild で書き出す。
#   $1 = export（手元に .ipa を作るだけ）か upload（そのまま App Store Connect に上げる）
export_archive() {
  local DEST="$1"
  cat > "$WORK/ExportOptions-$DEST.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>method</key><string>app-store-connect</string>
  <key>destination</key><string>$DEST</string>
  <key>teamID</key><string>$TEAM_ID</string>
  <key>signingStyle</key><string>automatic</string>
  <key>manageAppVersionAndBuildNumber</key><false/>
</dict>
</plist>
PLIST
  if ! xcodebuild -exportArchive -archivePath "$ARCHIVE" -exportOptionsPlist "$WORK/ExportOptions-$DEST.plist" \
      -exportPath "$WORK/$DEST" -allowProvisioningUpdates \
      -authenticationKeyPath "$ASC_KEY_PATH" -authenticationKeyID "$ASC_KEY_ID" \
      -authenticationKeyIssuerID "$ASC_ISSUER_ID" > "$LOGS/$DEST.log" 2>&1; then
    tail -120 "$LOGS/$DEST.log"
    # Xcode が書き出しの詳しい記録を別の場所に残すので、それも集めておく
    grep -oE "/[^ ]+\.xcdistributionlogs" "$LOGS/$DEST.log" | sort -u | while IFS= read -r D; do
      if [ -d "$D" ]; then cp -R "$D" "$LOGS/"; fi
    done
    return 1
  fi
  tail -30 "$LOGS/$DEST.log"
}

# まず手元に .ipa を書き出して、署名の中身を確かめる
export_archive export || { echo "署名に失敗しました（logs/export.log を見てください）"; exit 1; }
IPA=$(find "$WORK/export" -maxdepth 1 -name "*.ipa" -print -quit)
[ -n "$IPA" ] || { echo ".ipa ができていません"; exit 1; }
mkdir -p "$WORK/ipa"; ditto -x -k "$IPA" "$WORK/ipa"
SIGNED_APP=$(find "$WORK/ipa/Payload" -maxdepth 1 -name "*.app" -print -quit)
[ -n "$SIGNED_APP" ] || { echo ".ipa の中にアプリがありません"; exit 1; }
# 署名した人・アプリの名札・開発用でないことを確かめる。おかしいところがあれば行頭に「NG」を付けて書く
codesign -dvv "$SIGNED_APP" > "$LOGS/sign.txt" 2>&1 || true
codesign -d --entitlements - --xml "$SIGNED_APP" > "$LOGS/entitlements.plist" 2>/dev/null || true
GOT=$(plutil -extract application-identifier raw -o - "$LOGS/entitlements.plist" 2>/dev/null || echo "(なし)")
DEBUG=$(plutil -extract get-task-allow raw -o - "$LOGS/entitlements.plist" 2>/dev/null || echo "(なし)")
{
  echo "$(grep -m1 '^Authority=' "$LOGS/sign.txt" || echo 'Authority=(なし)') / application-identifier=$GOT / get-task-allow=$DEBUG"
  codesign --verify --strict "$SIGNED_APP" 2>>"$LOGS/verify.txt" || echo "NG 署名が正しくありません"
  [ "$GOT" = "$TEAM_ID.$BUNDLE_ID" ] || echo "NG application-identifier は $TEAM_ID.$BUNDLE_ID のはずです"
  [ "$DEBUG" != "true" ] || echo "NG 開発用の署名になっています"
} | tee "$LOGS/check.txt"
if grep -q "^NG " "$LOGS/check.txt"; then
  echo "署名の中身がおかしいので、上げずに止めます（logs/check.txt を見てください）"; exit 1
fi

echo "== 6. App Store Connect に上げる"
export_archive upload || { echo "アップロードに失敗しました（logs/upload.log を見てください）"; exit 1; }
echo "== 上げました。App Store Connect の TestFlight に出るまで、処理に数分〜数十分かかります"
