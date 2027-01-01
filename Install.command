#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
SRC="$ROOT/Source"
TEST="$ROOT/Tests"
if [[ ! -d "$SRC" ]]; then SRC="$ROOT"; TEST="$ROOT"; fi
DEST="$HOME/Applications/Book Workflow Manager.app"
finish() {
  echo
  if [[ -t 0 ]]; then read -r -p "Нажмите Enter, чтобы закрыть окно..." unused || true; fi
}
trap 'code=$?; if [[ $code != 0 ]]; then echo "Установка не завершена (код $code). Прочитайте сообщения выше."; fi; finish' EXIT
if [[ "$(uname -s)" != Darwin ]]; then
  echo "Этот установщик предназначен для macOS."; exit 1
fi
echo "Book Workflow Manager 1.6.4 — установка"
if ! /usr/bin/xcode-select -p >/dev/null 2>&1 || ! /usr/bin/xcrun --find swiftc >/dev/null 2>&1; then
  echo "Для одноразовой сборки нужны бесплатные Apple Command Line Tools."
  echo "Установите их в системном окне, затем повторно запустите Install.command."
  /usr/bin/xcode-select --install || true
  exit 0
fi
PYTHON=""
for candidate in "$(command -v python3 || true)" /usr/bin/python3 /usr/local/bin/python3 /opt/homebrew/bin/python3; do
  if [[ -n "$candidate" && -x "$candidate" ]] && "$candidate" -c 'import sys, sqlite3, zipfile, xml.etree.ElementTree; assert sys.version_info >= (3,7); assert sqlite3.sqlite_version_info >= (3,24,0)' >/dev/null 2>&1; then
    PYTHON="$candidate"; break
  fi
done
if [[ -z "$PYTHON" ]]; then
  echo "Требуется Python 3.7+ с поддержкой SQLite 3.24+. Обычно он доступен после установки Command Line Tools."
  echo "Если его нет, установите совместимый Python 3 с python.org и повторите установку."
  exit 1
fi
for attempt in {1..15}; do
  if ! /usr/bin/pgrep -x BookWorkflowManager >/dev/null 2>&1; then break; fi
  sleep 1
done
if /usr/bin/pgrep -x BookWorkflowManager >/dev/null 2>&1; then
  echo "Закройте ранее запущенный Book Workflow Manager, затем повторите установку."; exit 1
fi
ARCH="$(/usr/bin/uname -m)"
if [[ "$ARCH" = arm64 ]]; then MIN=11.0; else MIN=10.15; fi
export MACOSX_DEPLOYMENT_TARGET="$MIN"
BUILD="$(mktemp -d "$HOME/.bookworkflow-build.XXXXXX")"
trap 'code=$?; if [[ $code != 0 ]]; then echo "Установка не завершена (код $code). Прочитайте сообщения выше."; fi; /bin/rm -rf "$BUILD"; finish' EXIT
APP="$BUILD/Book Workflow Manager.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$SRC/Info.plist" "$APP/Contents/Info.plist"
cp "$SRC/manager.py" "$SRC/updater.py" "$SRC/translations.py" "$APP/Contents/Resources/"
# Keep the MIT notice with installed copies, including updates staged by older versions.
if [[ -f "$ROOT/LICENSE" ]]; then
  cp "$ROOT/LICENSE" "$APP/Contents/Resources/LICENSE"
else
  cat > "$APP/Contents/Resources/LICENSE" <<'BWM_MIT_LICENSE'
MIT License

Copyright (c) 2026 Book Workflow Manager contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
BWM_MIT_LICENSE
fi
"$PYTHON" -B "$SRC/translations.py" "$SRC/index.html" "$APP/Contents/Resources"
printf '%s\n' "$PYTHON" > "$APP/Contents/Resources/python-path.txt"
echo "Проверка модуля каталога..."
"$PYTHON" -B "$TEST/test_manager.py"
"$PYTHON" -B "$TEST/test_updater.py"
echo "Сборка приложения для $ARCH..."
/usr/bin/xcrun swiftc -swift-version 5 -O -target "$ARCH-apple-macosx$MIN" -framework Cocoa -framework WebKit -framework PDFKit -framework ImageIO -framework CoreGraphics \
  "$SRC/main.swift" -o "$APP/Contents/MacOS/BookWorkflowManager"
# A separate command-line executable cannot start another GUI app/Dock icon.
# Compile the same pinned source in helper-only mode (no NSApplication).
/usr/bin/xcrun swiftc -swift-version 5 -O -D BWM_HELPER -target "$ARCH-apple-macosx$MIN" -framework PDFKit -framework ImageIO -framework CoreGraphics \
  "$SRC/main.swift" -o "$APP/Contents/Resources/BWMNativeHelper"
/usr/bin/codesign --force --sign - "$APP/Contents/Resources/BWMNativeHelper"
/usr/bin/plutil -lint "$APP/Contents/Info.plist"
/usr/bin/codesign --force --sign - "$APP"
/usr/bin/codesign --verify --strict "$APP"
echo "Проверка создания мокапа и текстового слоя PDF..."
BWM_PDF_VALIDATOR="$APP/Contents/Resources/BWMNativeHelper" BWM_TEST_NATIVE_MOCKUP=1 "$PYTHON" -B "$TEST/test_manager.py" TestManager.test_native_mockup_render TestManager.test_native_pdf_text_counts
mkdir -p "$HOME/Applications"
if [[ -e "$DEST" ]]; then mv "$DEST" "$BUILD/previous.app"; fi
if ! mv "$APP" "$DEST"; then
  if [[ -e "$BUILD/previous.app" ]]; then mv "$BUILD/previous.app" "$DEST"; fi
  exit 1
fi
EXEC="$DEST/Contents/MacOS/BookWorkflowManager"
REGISTER="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
if [[ ! -x "$EXEC" ]]; then
  echo "Не найден исполняемый файл: $EXEC"
  if [[ -e "$BUILD/previous.app" ]]; then mv "$DEST" "$BUILD/failed.app"; mv "$BUILD/previous.app" "$DEST"; fi
  exit 1
fi
# Refresh the Launch Services registration after replacing an app at the same path.
if [[ -x "$REGISTER" ]]; then "$REGISTER" -f "$DEST" || true; fi
echo "Готово: $DEST"
echo "Ваши существующие книги и данные каталога не изменены."
if ! /usr/bin/open -n "$DEST"; then
  echo "Launch Services не запустил приложение. Запускаем исполняемый файл напрямую..."
  /usr/bin/nohup "$EXEC" </dev/null >"$HOME/.bookworkflow-launch.log" 2>&1 &
  PID=$!
  /bin/sleep 2
  if ! /bin/kill -0 "$PID" 2>/dev/null; then
    echo "Запуск не удался. Проверьте $HOME/.bookworkflow-launch.log"
    if [[ -e "$BUILD/previous.app" ]]; then mv "$DEST" "$BUILD/failed.app"; mv "$BUILD/previous.app" "$DEST"; "$REGISTER" -f "$DEST" || true; fi
    exit 1
  fi
  disown "$PID" || true
fi
