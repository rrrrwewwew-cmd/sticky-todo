# 便签待办

贴在桌面上的待办清单。窗口像一张便签：可以拖动、缩放、钉在最前，清单和任务都只保存在本机。

适合 Ubuntu 22.04（GNOME 42、Wayland）以及更新的 GNOME。界面是 Python + GTK 3，不用 Electron，也不用浏览器。托盘走 Ayatana AppIndicator（GNOME 42 在 Wayland 下没有旧的 Xembed 托盘），提醒走 libnotify。置顶用的是 GTK 的 `keep-above`，GNOME 在 Wayland 上通过 gtk-shell 处理，不调用 X11 接口。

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
- 可以从本机的 GNOME 待办（Evolution，一般在 `~/.local/share/evolution/tasks`）一次性导入。导入之后两边各存各的，不会继续同步。
- 菜单里可以在简体中文和 English 之间切换，默认中文。
- 系统托盘：显示或隐藏窗口、置顶、退出。
- 开机自启。
- 浅色和深色都会跟着系统；菜单里也可以手动选。

关闭窗口不会退出：程序留在托盘里，到点还能提醒。要退出，用托盘里的「退出」，或按 Ctrl+Q。没装托盘时，关闭窗口会直接退出。

## 依赖

Ubuntu 22.04 / 24.04 都可以用 apt 安装，不需要 pip：

```bash
sudo apt install \
  python3-gi \
  gir1.2-gtk-3.0 \
  gir1.2-notify-0.7 \
  gir1.2-ayatanaappindicator3-0.1 \
  gnome-shell-extension-appindicator
```

需要 Python 3.10 或更新版本（Ubuntu 22.04 自带 3.10）。

托盘图标要靠 GNOME 的 AppIndicator 扩展。Ubuntu 上扩展名一般是 `ubuntu-appindicators@ubuntu.com`。如果图标没出现，安装上面的包后重新登录，或执行：

```bash
gnome-extensions enable ubuntu-appindicators@ubuntu.com
```

其他 GNOME 环境里扩展名可能是 `appindicatorsupport@rgcjonas.gmail.com`。没有 Ayatana 时，程序会试旧的 `gir1.2-appindicator3-0.1`。两者都没有的话，窗口仍然能用，只是没有托盘，关闭即退出。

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

同时安装依赖：
```bash
./install.sh --install-deps
```

只安装程序、不写自启：

```bash
./install.sh --no-autostart
```

装好后从应用菜单打开「便签待办」，或在终端运行 `sticky-todo`。Ubuntu 一般已经把 `~/.local/bin` 放进 PATH；如果终端找不到命令，重新登录一次，或直接运行 `~/.local/bin/sticky-todo`。

## 开机自启

`./install.sh` 默认会写入自启项，并延迟大约 4 秒，等通知服务和托盘就绪。

不想开机就开：删掉 `~/.config/autostart/dev.stickytodo.StickyTodo.desktop`，或运行 `./install.sh --no-autostart` 再装一次。菜单里的「启动时显示窗口」只决定启动后窗口是否露出来；关掉它时，程序仍会在托盘里运行并提醒。

## 数据放在哪里

```text
~/.local/share/sticky-todo/data.json
```

如果设置了 `XDG_DATA_HOME`，文件在 `$XDG_DATA_HOME/sticky-todo/data.json`。测试或临时换位置可以用 `STICKY_TODO_DATA=/某个/路径.json`。

文件权限是 `0600`，目录是 `0700`。没有账号，没有网络，没有遥测。备份就复制这个 JSON。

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

通知要本机有通知服务（GNOME 自带）。勿扰模式开着时，系统可能把通知收起来。

## Wayland

在 GNOME Wayland 上：

- 拖动标题栏移动窗口，拖边缘调整大小，都是客户端装饰，不依赖 X11。
- 图钉调用 `gtk_window_set_keep_above`。GNOME 会通过自己的 gtk-shell 协议处理。如果某个合成器不理会置顶，窗口仍然在，托盘也能把它叫回来。
- 不会保存和恢复窗口坐标（Wayland 不提供全局坐标）。窗口大小会记住。在 X11 上则会顺便记住位置，第一次打开时靠在屏幕右上角。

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

Sticky Todo (便签待办) is a desktop sticky-note todo list for Ubuntu 22.04 or later (GNOME, Wayland). It uses Python and GTK 3. Lists and tasks are stored only on your machine.

### Dependencies

```bash
sudo apt install \
  python3-gi \
  gir1.2-gtk-3.0 \
  gir1.2-notify-0.7 \
  gir1.2-ayatanaappindicator3-0.1 \
  gnome-shell-extension-appindicator
```

Python 3.10 or newer is required. The tray icon needs the GNOME AppIndicator extension (`ubuntu-appindicators@ubuntu.com` on Ubuntu). If the icon does not appear, install the packages above and log in again, or run:

```bash
gnome-extensions enable ubuntu-appindicators@ubuntu.com
```

On other GNOME desktops the extension id may be `appindicatorsupport@rgcjonas.gmail.com`.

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

Use `./install.sh --install-deps` to install the apt packages, and `./install.sh --no-autostart` to skip login autostart. Uninstall with `./install.sh --uninstall`. Notes in `~/.local/share/sticky-todo/data.json` are kept.
