# 便签待办

贴在桌面上的待办清单。窗口像一张便签：可以拖动、缩放、钉在最前，清单和任务都只保存在本机。

适合常见的 Linux 桌面，包括 GNOME、KDE Plasma、Cinnamon、XFCE，以及同类环境。Ubuntu 22.04 / 24.04 的 GNOME（Wayland）同样适用，安装位置和以前一样，都在当前用户的 `~/.local`。界面是 Python + GTK 3，不用 Electron，也不用浏览器。托盘走 Ayatana AppIndicator（StatusNotifierItem），在 Wayland 上不依赖旧的 Xembed 托盘。提醒走 libnotify。置顶用 GTK 的 `keep-above`：X11 上是窗口管理器的置顶状态，Wayland 上由 GTK 交给合成器，不调用 X11 接口。合成器如果忽略置顶，窗口仍然能用，有托盘时托盘也能把它叫回来。

![便签待办界面](docs/screenshot.png)

## 能做什么

- 多张清单（第一次启动会有「工作」和「个人」），可以新建、重命名、删除。至少保留一张。
- 任务：添加、单击标题就地修改、删除、勾选完成。完成的任务会划掉并变淡。
- 子任务，也能拖动排序。
- 优先级（无 / 低 / 中 / 高）和截止日期（含时间）。过期的日期会标红。
- 到点用桌面通知提醒。可以准时，或提前 5 分钟、15 分钟、30 分钟、1 小时、1 天。
- 在清单里拖动任务左侧的手柄排序。正在搜索或筛选时不能排序，免得把看不见的任务插乱。
- 搜索当前清单，并按未完成、今天、已安排、已完成、过期、优先级筛选。
- 标题栏可以把便签收成桌面上的小块，小块显示今天还没完成的任务数。置顶时小块也保持在最前。点小块展开，和缩进托盘不是一回事。
- 任务可以每天或每周重复。勾选完成后会排到下一次，不会堆出一串已完成的副本。
- 每条任务可以写备注，行上只显示有没有备注。
- 清单可以点一个淡淡的颜色标记，方便区分。
- 点到期通知会打开对应任务；窗口如果藏着或收成小块，会先展开。
- 可选：从本机的 GNOME 待办（Evolution，一般在 `~/.local/share/evolution/tasks`）一次性导入。没有这份数据也可以正常使用。导入之后两边各存各的，不会继续同步。
- 菜单里可以在简体中文和 English 之间切换，默认中文。
- 系统托盘：显示或隐藏窗口、置顶、退出。桌面没有托盘时，窗口照常使用，关闭即退出。
- 开机自启（XDG autostart）。
- 外观可以跟随系统，也可以在菜单里选浅色或深色。手动选择会一直盖过系统，直到改回「跟随系统」。

关闭窗口不会退出：程序留在托盘里，到点还能提醒。要退出，用托盘或菜单里的「退出」，或按 Ctrl+Q。没有托盘（或托盘宿主还没起来）时，关闭窗口会直接退出，而不是把窗口藏到一个看不见的图标里。

## 依赖

需要 Python 3.10 或更新版本。用发行版自己的包安装，不需要 pip。

Debian / Ubuntu：

```bash
sudo apt install \
  python3-gi \
  gir1.2-gtk-3.0 \
  gir1.2-notify-0.7 \
  gir1.2-ayatanaappindicator3-0.1
```

Fedora：

```bash
sudo dnf install \
  python3-gobject \
  gtk3 \
  libnotify \
  libayatana-appindicator-gtk3
```

Arch Linux：

```bash
sudo pacman -S --needed \
  python-gobject \
  gtk3 \
  libnotify \
  libayatana-appindicator
```

没有 Ayatana 时，程序会试旧的 AppIndicator 绑定（Debian 上是 `gir1.2-appindicator3-0.1`）。两者都没有的话，窗口仍然能用，只是没有托盘，关闭即退出。

GNOME 不会自己画出这类状态图标，需要 AppIndicator 扩展。只在 GNOME 上、并且托盘图标没有出现时才需要它。Ubuntu 上扩展名一般是 `ubuntu-appindicators@ubuntu.com`（发行版往往已经启用）。其他 GNOME 环境可能是 `appindicatorsupport@rgcjonas.gmail.com`。KDE Plasma、Cinnamon，以及面板里有 StatusNotifier 插件的 XFCE，通常已经能显示图标，不必安装这个扩展。

```bash
# 仅 GNOME，可选
sudo apt install gnome-shell-extension-appindicator
gnome-extensions enable ubuntu-appindicators@ubuntu.com
```

Fedora 和 Arch 上的包名同样是 `gnome-shell-extension-appindicator`。安装后重新登录，或用 `gnome-extensions enable` 启用对应的扩展名。

## 直接运行

在源码目录：

```bash
./sticky-todo
```

也可以：

```bash
python3 -m sticky_todo
```

这是唯一的程序入口。安装之后命令同样是 `sticky-todo`。

## 安装到本机

```bash
./install.sh
```

脚本会把程序复制到：

| 用途 | 位置 |
| --- | --- |
| 程序 | `~/.local/lib/sticky-todo/` |
| 命令 | `~/.local/bin/sticky-todo` |
| 应用菜单 | `~/.local/share/applications/dev.stickytodo.StickyTodo.desktop` |
| 开机自启 | `~/.config/autostart/dev.stickytodo.StickyTodo.desktop` |
| 图标 | `~/.local/share/icons/hicolor/` |

桌面文件里的启动命令是绝对路径，不依赖 `~/.local/bin` 是否在 PATH 里，所以登录后自启也能找到程序。

同时安装依赖（按当前系统选择 apt、dnf 或 pacman，需要 sudo）。这一步只安装上面的运行库，不会把 GNOME 扩展当成必需项：

```bash
./install.sh --install-deps
```

只查看将使用的依赖、不复制文件：

```bash
./install.sh --print-deps
```

只安装程序、不写自启：

```bash
./install.sh --no-autostart
```

装好后从应用菜单打开「便签待办」，或在终端运行 `sticky-todo`。有的发行版已经把 `~/.local/bin` 放进 PATH；如果终端找不到命令，重新登录一次，或直接运行 `~/.local/bin/sticky-todo`。

在 GNOME 上，如果库已经装好但状态栏仍然没有图标，安装结束时会另外提示可选的 AppIndicator 扩展。其他桌面不会收到这条提示。

## 开机自启

`./install.sh` 默认写入 `~/.config/autostart` 里的桌面文件，这是 XDG 自启，GNOME、KDE、Cinnamon、XFCE 都会读。文件里同时带有 `X-GNOME-Autostart-enabled` 和大约 4 秒的 `X-GNOME-Autostart-Delay`，方便 GNOME 等通知和托盘就绪；这是附加项，不是唯一的自启方式。

不想开机就开：删掉 `~/.config/autostart/dev.stickytodo.StickyTodo.desktop`，或运行 `./install.sh --no-autostart` 再装一次。菜单里的「启动时显示窗口」只决定启动后窗口是否露出来；关掉它时，程序仍会在托盘里运行并提醒（没有托盘时窗口会照常显示）。

## 数据放在哪里

```text
~/.local/share/sticky-todo/data.json
```

如果设置了 `XDG_DATA_HOME`，文件在 `$XDG_DATA_HOME/sticky-todo/data.json`。测试或临时换位置可以用 `STICKY_TODO_DATA=/某个/路径.json`。

文件权限是 `0600`，目录是 `0700`。没有账号，没有网络，没有遥测。备份就复制这个 JSON。外观（跟随系统 / 浅色 / 深色）和语言也写在这个文件里。

如果文件损坏，下次启动会把它改名为 `data.json.bak`，然后用一张空白便签重新开始，并在窗口顶部说明。

卸载不会删除这份数据。

## 快捷键

| 按键 | 作用 |
| --- | --- |
| Ctrl+N | 新建任务 |
| Ctrl+Shift+N | 新建清单 |
| Ctrl+F | 搜索 |
| Ctrl+D | 完成或取消完成 |
| Space | 焦点在任务上时切换完成 |
| F2 | 编辑选中的任务 |
| Delete | 删除选中的任务 |
| Ctrl+↑ / Ctrl+↓ | 上移或下移任务 |
| Ctrl+P | 置顶或取消置顶 |
| Ctrl+M | 收成小块或展开 |
| Ctrl+W | 隐藏到托盘 |
| Ctrl+Q | 退出 |
| Esc | 关闭搜索或取消编辑 |
| Enter | 添加任务或保存编辑 |

菜单里也有一份「快捷键」说明。删掉的任务或子任务可以在底部点「撤销」。

## 提醒

菜单里的「提前提醒」决定通知比截止时间早多久。程序大约每 20 秒看一次，启动两秒后也会看一次。同一个截止时间只通知一次；改了日期会再通知。已完成的任务不提醒。一次到期太多时，会合成一条通知。点通知上的「查看」会打开对应清单并闪一下那条任务。

通知要本机有通知服务（GNOME、KDE Plasma，或其他提供 libnotify 的服务）。勿扰模式开着时，系统可能把通知收起来。

## 外观

菜单里的外观有「跟随系统」「浅色」「深色」，选择保存在 `data.json`。

- 浅色或深色会一直盖过系统，直到改回「跟随系统」。
- 「跟随系统」在 GNOME 上读取 `org.gnome.desktop.interface` 的 `color-scheme`。
- 其他桌面，以及 GNOME 没有明确偏好时，读取 Freedesktop 的 `org.freedesktop.appearance` `color-scheme`（xdg-desktop-portal 或同名 GSettings）、GTK 主题名，以及 GTK 的深色偏好。

## Wayland 与置顶

- 拖动标题栏移动窗口，拖边缘调整大小，都是客户端装饰，不依赖 X11。
- 图钉调用 `gtk_window_set_keep_above`。程序不会在 Wayland 上调用 X11 接口。GNOME 会通过 gtk-shell 处理置顶。KDE、Sway 和其他合成器可能忽略这个请求；窗口仍然在，有托盘时托盘的「显示」也能把它叫回来。
- 不会在 Wayland 上保存和恢复窗口坐标（Wayland 不提供全局坐标）。窗口大小会记住。在 X11 上则会顺便记住位置，第一次打开时靠在屏幕右上角。

## 卸载

在源码目录：

```bash
./install.sh --uninstall
```

这会去掉程序、菜单项、图标和自启项。`data.json` 会留下。

## 开发

```bash
python3 -m unittest discover -s tests -v
./sticky-todo --check
```

`--check` 会导入界面模块；有显示器时还会把窗口搭起来走一遍添加任务、子任务和主题，然后关掉。数据层测试不需要显示器。


## License

MIT. See `LICENSE`. Copyright (c) 2026 li.

## English

Sticky Todo (便签待办) is a desktop sticky-note todo list for common Linux desktops: GNOME, KDE Plasma, Cinnamon, XFCE, and similar sessions. Ubuntu 22.04 and 24.04 with GNOME on Wayland remain supported, with the same per-user install under `~/.local`. It uses Python and GTK 3. Lists and tasks stay on this computer. There is no account and no cloud sync.

The tray uses Ayatana AppIndicator (StatusNotifierItem), which Wayland desktops can show without the legacy Xembed tray. Notifications use libnotify. Always-on-top uses GTK `keep-above` and does not call X11-only APIs on Wayland. A compositor may ignore keep-above; the window still works, and a tray can show it again.

![Sticky Todo window](docs/screenshot.png)

### Dependencies

Python 3.10 or newer. Install the distro packages; pip is not required.

Debian / Ubuntu:

```bash
sudo apt install \
  python3-gi \
  gir1.2-gtk-3.0 \
  gir1.2-notify-0.7 \
  gir1.2-ayatanaappindicator3-0.1
```

Fedora:

```bash
sudo dnf install \
  python3-gobject \
  gtk3 \
  libnotify \
  libayatana-appindicator-gtk3
```

Arch Linux:

```bash
sudo pacman -S --needed \
  python-gobject \
  gtk3 \
  libnotify \
  libayatana-appindicator
```

Without either Ayatana AppIndicator or the older AppIndicator typelib, the window still runs. Closing it quits, because there is no tray to restore it.

The GNOME AppIndicator shell extension is optional. It is only needed on GNOME when the status icon does not appear. Ubuntu's extension id is usually `ubuntu-appindicators@ubuntu.com`; other GNOME sessions may use `appindicatorsupport@rgcjonas.gmail.com`. KDE Plasma, Cinnamon, and XFCE with a StatusNotifier plugin already show these icons. The package name on Debian, Fedora, and Arch is `gnome-shell-extension-appindicator`. Enable it with `gnome-extensions enable`, then log in again.

Importing GNOME To Do / Evolution tasks (`~/.local/share/evolution/tasks`) is optional and one-shot. The app does not require Evolution, and it does not keep the two stores in sync.

### Appearance

The menu offers Follow system, Light, and Dark. The choice is stored in `data.json`. Light or Dark stays in effect until you switch back to Follow system. Follow system reads GNOME's `color-scheme` on a GNOME session, and otherwise the Freedesktop `org.freedesktop.appearance` color-scheme (xdg-desktop-portal or the matching GSettings key), the GTK theme name, and GTK's prefer-dark flag.

### Run from source

```bash
./sticky-todo
```

Or:

```bash
python3 -m sticky_todo
```

### Install

```bash
./install.sh
```

Files land in the same places on every distro:

| Role | Path |
| --- | --- |
| Program | `~/.local/lib/sticky-todo/` |
| Command | `~/.local/bin/sticky-todo` |
| Menu entry | `~/.local/share/applications/dev.stickytodo.StickyTodo.desktop` |
| Autostart | `~/.config/autostart/dev.stickytodo.StickyTodo.desktop` |
| Icons | `~/.local/share/icons/hicolor/` |

`./install.sh --install-deps` installs the runtime libraries with apt, dnf, or pacman. It does not treat the GNOME extension as required. `./install.sh --print-deps` only prints that plan. `./install.sh --no-autostart` skips login autostart. `./install.sh --uninstall` removes the program and leaves `~/.local/share/sticky-todo/data.json` in place.

Autostart is an XDG desktop file. `X-GNOME-Autostart-enabled` and a short delay are extra keys for GNOME, not the only mechanism.

If `sticky-todo` is not on `PATH`, run `~/.local/bin/sticky-todo`. The desktop and autostart files use an absolute path, so login does not depend on `PATH`.
