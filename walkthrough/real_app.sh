#!/bin/bash
# 配布している Mac 用アプリそのものを日本語で開き、上のメニューバーの名前と、最後の「試す」を確かめる。
#   real_app.sh <Oncemore.app> <project folder> <pictures>
set -u
APP="$1"; PROJECT="$2"; TO="$3"; mkdir -p "$TO"
snap() { screencapture -x -t jpg "$TO/$1.jpg" && echo "絵: $1"; }
ONCEMORE_UPDATE_AT_START=0 ONCEMORE_CONFIG="$PWD/out/config-app" ONCEMORE_PROJECT="$PROJECT" \
  "$APP/Contents/MacOS/Oncemore" -AppleLanguages '(ja)' -AppleLocale ja_JP > out/app.log 2>&1 &
PID=$!
sleep 14
osascript -e 'tell application "System Events" to tell process "Oncemore" to set frontmost to true'
osascript -e 'tell application "System Events" to tell process "Oncemore" to get name of every menu bar item of menu bar 1'
echo "ファイルの項目:"
osascript -e 'tell application "System Events" to tell process "Oncemore" to get name of every menu item of menu 1 of menu bar item "ファイル" of menu bar 1'
snap 1-アプリを開いたところ
osascript -e 'tell application "System Events" to tell process "Oncemore" to click menu bar item "ファイル" of menu bar 1'
sleep 1; snap 2-ファイルのメニュー
osascript -e 'tell application "System Events" to key code 53'
osascript -e 'tell application "System Events" to tell process "Oncemore" to click menu item "別名で保存…" of menu 1 of menu bar item "ファイル" of menu bar 1' && sleep 2 && snap 3-別名で保存
osascript -e 'tell application "System Events" to key code 53'; sleep 1
osascript -e 'tell application "System Events" to tell process "Oncemore" to click menu item "ディスクを試す（プロジェクトプレビュー）" of menu 1 of menu bar item "ファイル" of menu bar 1'
sleep 4; snap 4-試す-はじめ
osascript -e 'tell application "System Events" to key code 124'; sleep 1; snap 5-試す-右を1回
osascript -e 'tell application "System Events" to key code 124'; sleep 1; snap 6-試す-右を2回
kill "$PID"; sleep 2; tail -5 out/app.log
exit 0
