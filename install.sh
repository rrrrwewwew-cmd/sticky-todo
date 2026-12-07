#!/usr/bin/env bash
# Install 便签待办 into the current user's home directory. No root required
# unless --install-deps is passed. Dependencies follow apt, dnf, or pacman.
# The GNOME AppIndicator extension is never required.
set -euo pipefail

SOURCE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${HOME}/.local/lib/sticky-todo"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${HOME}/.local/share/applications"
AUTOSTART_DIR="${HOME}/.config/autostart"
ICON_ROOT="${HOME}/.local/share/icons/hicolor"
DESKTOP_ID="dev.stickytodo.StickyTodo"
TEMPLATE="${SOURCE}/packaging/sticky-todo.desktop.in"

INSTALL_DEPS=0
AUTOSTART=1
ACTION=install

usage() {
  cat <<'EOF'
用法：
  ./install.sh [--install-deps] [--no-autostart]
  ./install.sh --print-deps
  ./install.sh --uninstall

  --install-deps   安装 GTK、通知和托盘库（apt、dnf 或 pacman，需要 sudo）
  --print-deps     只打印将使用的依赖，不复制文件
  --no-autostart   不写入开机自启
  --uninstall      移除程序、桌面项、图标和自启项（保留便签数据）

GNOME 的 AppIndicator 扩展不是必需项。只在 GNOME 会话里、并且还没有
状态图标时，脚本才会建议安装它。
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --install-deps) INSTALL_DEPS=1 ;;
    --no-autostart) AUTOSTART=0 ;;
    --print-deps) ACTION=print-deps ;;
    --uninstall) ACTION=uninstall ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数：$1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

deps_py() {
  PYTHONPATH="${SOURCE}" python3 -m sticky_todo.linux_deps "$@"
}

load_deps() {
  local report
  report="$(deps_py shell)" || exit 1
  # shellcheck disable=SC2086
  eval "${report}"
}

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

if [[ "${ACTION}" == "print-deps" ]]; then
  deps_py shell
  deps_py messages
  exit 0
fi

load_deps

if [[ "${INSTALL_DEPS}" -eq 1 ]]; then
  if [[ -z "${install_required}" ]]; then
    echo "认不出当前发行版的包管理器。请按 README 安装 PyGObject、GTK 3、libnotify 和 Ayatana AppIndicator。" >&2
    exit 2
  fi
  if [[ -n "${update_command}" ]]; then
    bash -c "${update_command}"
  fi
  bash -c "${install_required}"
  load_deps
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
    # X-GNOME-* is an extra hint for GNOME. The file in ~/.config/autostart
    # is what other desktops read (XDG autostart).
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

deps_py messages >&2
if [[ -n "${missing_required}" ]]; then
  exit 1
fi
