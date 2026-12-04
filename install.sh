#!/usr/bin/env bash
# Install 便签待办 into the current user's home directory. No root required
# unless --install-deps is passed.
set -euo pipefail

SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${HOME}/.local/lib/sticky-todo"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${HOME}/.local/share/applications"
AUTOSTART_DIR="${HOME}/.config/autostart"
ICON_ROOT="${HOME}/.local/share/icons/hicolor"
DESKTOP_ID="dev.stickytodo.StickyTodo"
TEMPLATE="${SOURCE}/packaging/sticky-todo.desktop.in"

REQUIRED=(
  python3-gi
  gir1.2-gtk-3.0
  gir1.2-notify-0.7
  gir1.2-ayatanaappindicator3-0.1
)
# The shell extension is what actually draws the icon on GNOME. The app still
# runs without it; the window just has no tray.
RECOMMENDED=(
  gnome-shell-extension-appindicator
)
DEPS=("${REQUIRED[@]}" "${RECOMMENDED[@]}")

INSTALL_DEPS=0
AUTOSTART=1

usage() {
  cat <<'EOF'
用法：
  ./install.sh [--install-deps] [--no-autostart]
  ./install.sh --uninstall

  --install-deps   用 apt 安装 GTK、通知和托盘依赖（需要 sudo）
  --no-autostart   不写入开机自启
  --uninstall      移除程序、桌面项、图标和自启项（保留便签数据）
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --install-deps) INSTALL_DEPS=1 ;;
    --no-autostart) AUTOSTART=0 ;;
    --uninstall) ACTION=uninstall ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数：$1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

ACTION="${ACTION:-install}"

remove_icons() {
  local rel
  for rel in \
    22x22/apps/sticky-todo.png \
    24x24/apps/sticky-todo.png \
    32x32/apps/sticky-todo.png \
    48x48/apps/sticky-todo.png \
    64x64/apps/sticky-todo.png \
    scalable/apps/sticky-todo.svg
  do
    rm -f "${ICON_ROOT}/${rel}"
  done
}

uninstall() {
  rm -f "${BIN_DIR}/sticky-todo"
  rm -rf "${DEST}"
  rm -f "${APP_DIR}/${DESKTOP_ID}.desktop"
  rm -f "${AUTOSTART_DIR}/${DESKTOP_ID}.desktop"
  remove_icons
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APP_DIR}" >/dev/null 2>&1 || true
  fi
  echo "已卸载便签待办。数据仍保留在 ${XDG_DATA_HOME:-${HOME}/.local/share}/sticky-todo/"
}

if [[ "${ACTION}" == "uninstall" ]]; then
  uninstall
  exit 0
fi

if [[ "${INSTALL_DEPS}" -eq 1 ]]; then
  sudo apt-get update
  sudo apt-get install -y "${DEPS[@]}"
fi

missing=()
for pkg in "${REQUIRED[@]}"; do
  if ! dpkg -s "${pkg}" >/dev/null 2>&1; then
    missing+=("${pkg}")
  fi
done
recommended_missing=()
for pkg in "${RECOMMENDED[@]}"; do
  if ! dpkg -s "${pkg}" >/dev/null 2>&1; then
    recommended_missing+=("${pkg}")
  fi
done

if [[ ${#missing[@]} -gt 0 ]]; then
  echo "还缺少这些软件包：${missing[*]}" >&2
  echo "可以运行： ./install.sh --install-deps" >&2
  echo "或： sudo apt install ${missing[*]}" >&2
fi

rm -rf "${DEST}"
mkdir -p "${DEST}" "${BIN_DIR}" "${APP_DIR}"
cp -a "${SOURCE}/sticky_todo" "${DEST}/sticky_todo"
cp -a "${SOURCE}/sticky-todo" "${DEST}/sticky-todo"
chmod 755 "${DEST}/sticky-todo"
find "${DEST}" -type d -name '__pycache__' -prune -exec rm -rf {} +
ln -sfn "${DEST}/sticky-todo" "${BIN_DIR}/sticky-todo"

copy_icons() {
  local rel src dst
  for rel in \
    22x22/apps/sticky-todo.png \
    24x24/apps/sticky-todo.png \
    32x32/apps/sticky-todo.png \
    48x48/apps/sticky-todo.png \
    64x64/apps/sticky-todo.png \
    scalable/apps/sticky-todo.svg
  do
    src="${SOURCE}/sticky_todo/icons/hicolor/${rel}"
    dst="${ICON_ROOT}/${rel}"
    mkdir -p "$(dirname "${dst}")"
    cp -f "${src}" "${dst}"
  done
}
copy_icons

EXEC="${DEST}/sticky-todo"
ICON="${DEST}/sticky_todo/icons/hicolor/scalable/apps/sticky-todo.svg"
DESKTOP_FILE="${APP_DIR}/${DESKTOP_ID}.desktop"
AUTOSTART_FILE="${AUTOSTART_DIR}/${DESKTOP_ID}.desktop"

EXEC="${EXEC}" ICON="${ICON}" SRC="${TEMPLATE}" DESTFILE="${DESKTOP_FILE}" python3 - <<'PY'
import os
from pathlib import Path
text = Path(os.environ["SRC"]).read_text(encoding="utf-8")
text = text.replace("@EXEC@", os.environ["EXEC"]).replace("@ICON@", os.environ["ICON"])
if not text.endswith("\n"):
    text += "\n"
Path(os.environ["DESTFILE"]).write_text(text, encoding="utf-8")
PY

if [[ "${AUTOSTART}" -eq 1 ]]; then
  mkdir -p "${AUTOSTART_DIR}"
  {
    cat "${DESKTOP_FILE}"
    printf '%s\n' "X-GNOME-Autostart-enabled=true" "X-GNOME-Autostart-Delay=4"
  } > "${AUTOSTART_FILE}"
else
  rm -f "${AUTOSTART_FILE}"
fi

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "${ICON_ROOT}" >/dev/null 2>&1 || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "${APP_DIR}" >/dev/null 2>&1 || true
fi

echo "已安装便签待办。"
echo "  启动： ${BIN_DIR}/sticky-todo"
echo "  菜单： 便签待办"
if [[ "${AUTOSTART}" -eq 1 ]]; then
  echo "  自启： ${AUTOSTART_FILE}"
else
  echo "  自启： 未写入"
fi
echo "  数据： ${XDG_DATA_HOME:-${HOME}/.local/share}/sticky-todo/data.json"
if [[ ${#recommended_missing[@]} -gt 0 ]]; then
  echo "建议再安装（托盘图标）： sudo apt install ${recommended_missing[*]}" >&2
fi
if [[ ${#missing[@]} -gt 0 ]]; then
  echo "依赖还没装齐，装好之前程序起不来。" >&2
  exit 1
fi
