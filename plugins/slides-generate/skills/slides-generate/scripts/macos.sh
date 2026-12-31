#!/bin/sh
# Run the packaged tools with a local Python. Do not install or alter the user's shell.
set -eu
case "${1:-}" in
  startup|preferences|build) tool=$1; shift ;;
  *) echo '用法：/bin/sh scripts/macos.sh startup|preferences|build [參數]' >&2; exit 2 ;;
esac
dir=$(CDPATH='' cd -P "$(dirname "$0")" && pwd)
run_with() {
    [ -n "$1" ] && [ -x "$1" ] || return 0
    case "$1" in
      /usr/bin/python3|/usr/bin/python)
        # Avoid triggering the developer tools installation dialog.
        /usr/bin/xcode-select -p >/dev/null 2>&1 || return 0 ;;
    esac
    if "$1" -I -B -S -X utf8 -c 'import sys, http.server, json; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
        python=$1
        shift
        exec "$python" -I -B -S -X utf8 "$dir/$tool.py" "$@"
    fi
}
if [ -n "${SLIDES_PYTHON:-}" ]; then
    run_with "$SLIDES_PYTHON" "$@"
    echo 'SLIDES_PYTHON 指定的 Python 無法使用。請確認完整路徑和版本（3.9 以上）。' >&2
    exit 1
fi
if [ -n "${VIRTUAL_ENV:-}" ]; then
    run_with "$VIRTUAL_ENV/bin/python3" "$@"
fi
run_with "$(command -v python3 || true)" "$@"
run_with "$(command -v python || true)" "$@"
for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/bin/python3; do
    run_with "$candidate" "$@"
done
echo '找不到可用的 Python 3.9 以上版本。請用 SLIDES_PYTHON 指定現有的 Python 3 完整路徑，再重新開啟設定。' >&2
exit 1
