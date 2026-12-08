# iterm2-claude-image

在 iTerm2 里用 **mosh** 连 Linux 服务器时，也能在服务器上的 **Claude Code** 对话中看到清晰的图片。在 tmux 里也能用。

用的命令叫 `mosh-cc`（mosh + Claude Code）。

```
mosh-cc myserver    # 代替 mosh myserver
```

连上后照常使用 `claude`。`imgcat` 输出的图片、Claude 发给你的图片、inline-images 插件画的图，都会直接显示在对话里，由 iTerm2 原生绘制，滚动时不会变糊。

## 为什么需要它

Claude Code 显示图片用的是 kitty 图片协议，分两部分：

1. **图片数据**（`ESC _ G … ESC \`）：把图片交给终端，并给它一个编号。
2. **占位字符**（U+10EEEE 加上表示行、列的组合符号，用前景色表示图片编号）：告诉终端在哪些格子里画这张图。

mosh 只同步屏幕上的文字：占位字符能原样传过来，图片数据却会被丢掉，所以只能看到空白。mosh-cc 的做法是让图片数据绕开 mosh，改走一条 ssh 连接：

```
服务器: claude → ccimg ─ 文字和占位字符 ──── mosh ───→ Mac: iTerm2 标签页
                   │                                          ↑ inject
                   └─ 图片数据 → ~/.cache/ccimg/<pid>.apc      │
                                  → ccimg-follow ── ssh ──→ Mac: watch.py
```

iTerm2 收到图片数据，又看到 mosh 传来的占位字符，就在对应位置画出图片。图片晚到也没关系，iTerm2 会自动补画。

## 各部分的作用

| 位置 | 文件 | 作用 |
|---|---|---|
| Mac | `mac/mosh-cc` → `~/.local/bin/mosh-cc` | 记下当前 iTerm2 标签页，在后台启动 `watch.py`，然后运行 `mosh` |
| Mac | `mac/watch.py` → `~/.local/share/mosh-cc/watch.py` | 通过 ssh 运行服务器上的 `ccimg-follow`，把读到的图片数据经 iTerm2 Python API 交给这个标签页；断线自动重连，标签页关闭后自动退出 |
| 服务器 | `server/ccimg` → `~/.local/bin/ccimg` | 在伪终端里运行 Claude Code，截取它输出的图片数据（含 tmux 透传格式），并做下面三件事 |
| 服务器 | `server/ccimg-follow` → `~/.local/bin/ccimg-follow` | 把所有正在运行的 `ccimg` 存下的图片数据发出去：先补发已有的，再持续发新的 |

`ccimg` 做的三件事：

- **文件路径改成数据**：Claude Code 常常只发一个文件路径（`t=f`），让终端自己读文件，但 iTerm2 在另一台机器上，读不到。`ccimg` 会读出文件内容，改成直接带数据。
- **编号改成全局唯一**：在 tmux 里，每个 Claude Code 进程都从 1 开始给图片编号，多个会话会撞号、互相串图。`ccimg` 给每个编号换一个随机的 24 位号码，并同步改写占位字符的颜色。
- **启动参数**：自动加上全屏模式（`--settings '{"tui":"fullscreen"}'`）和 `CLAUDE_CODE_FORCE_TERMINAL_IMAGES=1`。经典模式下 Claude Code 不会发出图片；经过 mosh 后它也无法确认终端支持图片，所以要强制打开。

图片数据在服务器上按进程存在 `~/.cache/ccimg/<pid>.apc`，Claude Code 退出时自动删除。Mac 上不落盘，只存在于 iTerm2 那个标签页的内存里。

## 要求

- **Mac**：iTerm2，版本要支持 kitty 图片协议的 Unicode 占位字符（已在 3.7.10beta1 上验证）；打开 Python API（Settings → General → Magic → Enable Python API）；有 `iterm2` 模块的 Python；mosh；能免密 `ssh 服务器`。
- **服务器**：Linux，Python 3、zsh、Claude Code；用 tmux 的话要 3.x。

## 安装

1. **Mac 端和服务器端脚本**：
   ```
   ./install.sh myserver
   ```
   这一步会把脚本装到两边的 `~/.local/bin`，并在服务器上：
   - 在 `~/.zshrc` 末尾加上 `alias claude=ccimg`；
   - 在 `~/.tmux.conf` 末尾加上 `set -as terminal-features ",xterm-256color:RGB"`，打开真彩色，图片编号藏在颜色里，降成 256 色就对不上了。

2. **Mac 的 Python**：`watch.py` 默认用 PATH 里的 `python3`。如果它没有 `iterm2` 模块，可以安装：
   ```
   python3 -m pip install iterm2
   ```
   如果 python3 不允许直接 pip 安装（比如 Homebrew 的 Python，PEP 668），`install.sh` 会自动在 `~/.local/share/mosh-cc/venv` 建一个虚拟环境装进去，`mosh-cc` 会优先使用它。也可以设置 `MOSH_CC_PYTHON=/path/to/python3` 指定别的 Python。在 anaconda 里，最新版的 `iterm2` 和 mitmproxy 9 对 protobuf 版本要求冲突，可以用 `pip install "iterm2==2.30" "protobuf<5"`。

3. **服务器上的 inline-images 插件**（可选，但 `imgcat` 的图片要靠它）：
   ```
   claude plugin marketplace add chrisns/claude-image-cli-mod
   claude plugin install inline-images@claude-image-cli-mod --scope user
   echo '{"python":"/usr/bin/python3","renderer":"image"}' | claude plugin configure inline-images@claude-image-cli-mod --values-stdin
   python3 -m pip install Pillow
   ```
   `renderer` 必须是 `image`：默认的 `auto` 经过 mosh 时只会画色块。

4. **已经开着的 tmux 会话**：改配置之前就在运行的 shell 和 tmux 客户端不会自动生效：
   - 在 shell 里运行一次 `source ~/.zshrc`，或者开个新窗口；
   - 断开 tmux 再重新连上（`Ctrl-b d`，再 `tmux attach -t 会话名`），真彩色设置才会生效。

## 使用

```
mosh-cc myserver               # 和 mosh 一样，后面可以加 mosh 的参数
```

- 不在 iTerm2 里运行时，`mosh-cc` 会退化成普通的 `mosh`。
- 直接用 ssh 连服务器时，`ccimg` 也会把图片数据照常输出给终端，图片同样能显示。
- 通过管道或脚本调用（非终端）`claude` 时，`ccimg` 直接运行原版 `claude`，不做任何处理。

## 排查

| 现象 | 检查 |
|---|---|
| 图片位置一片空白 | 看 `~/Library/Logs/mosh-cc/` 里最新的日志，有没有 `inject … bytes`。没有的话，在服务器上看 `ls ~/.cache/ccimg/` |
| 服务器上 `~/.cache/ccimg/` 是空的 | `claude` 没有经过 `ccimg`：运行 `type claude`，应该显示 `claude is an alias for ccimg` |
| 在 tmux 里图片显示错乱或者是空白 | tmux 客户端是不是在加真彩色之前连上的；重新 attach |
| 输入框里冒出 `Gi=…;OK` 这类字符 | iTerm2 的回复被当成了键盘输入；确认 Mac 上的 `watch.py` 是最新版（它会给每条命令加 `q=2`） |
| 显示的是色块 | 服务器上 inline-images 的 `renderer` 不是 `image` |

## 限制

- 本地只支持 iTerm2。
- 通过 `ccimg` 启动的 Claude Code 都会用全屏模式。
- 同时开着几个 `mosh-cc` 标签页时，每个标签页都会收到所有图片。显示不会出错，只是多占一点 iTerm2 内存。
- 如果 Claude Code 用占位字符的第三个组合符号来表示编号的高位（编号超过 255 时才会用到），改编号的逻辑不认识它。目前没遇到过。

## 测试

```
python3 tests/test_mosh_cc.py
```

测试包括：截取和原样转发（随机切分 500 次）、编号改写、文件路径改写，以及 `q=2` 静音。

## 许可证

MIT，见 [LICENSE](LICENSE)。
