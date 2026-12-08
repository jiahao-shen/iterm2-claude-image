#!/bin/bash
# 安装 mosh-cc。
#
#   ./install.sh            只装 Mac 端
#   ./install.sh HOST       Mac 端 + 服务器 HOST（需能免密 ssh HOST）
set -euo pipefail
cd "$(dirname "$0")"

echo "== Mac 端"
mkdir -p ~/.local/bin ~/.local/share/mosh-cc
install -m 755 mac/mosh-cc ~/.local/bin/mosh-cc
install -m 644 mac/watch.py ~/.local/share/mosh-cc/watch.py
if [ -n "${MOSH_CC_PYTHON:-}" ]; then
  "$MOSH_CC_PYTHON" -c "import iterm2" 2>/dev/null || echo "提示：$MOSH_CC_PYTHON 里没有 iterm2 模块"
elif python3 -c "import iterm2" 2>/dev/null; then
  echo "使用 python3 里已有的 iterm2 模块"
else
  echo "python3 里没有 iterm2 模块，在 ~/.local/share/mosh-cc/venv 建虚拟环境安装"
  python3 -m venv ~/.local/share/mosh-cc/venv
  ~/.local/share/mosh-cc/venv/bin/python -m pip install -q iterm2
  ~/.local/share/mosh-cc/venv/bin/python -c "import iterm2" && echo "iterm2 模块已装进虚拟环境"
fi
echo "已安装 ~/.local/bin/mosh-cc 和 ~/.local/share/mosh-cc/watch.py"

[ $# -ge 1 ] || exit 0
host="$1"

echo "== 服务器 $host"
ssh "$host" 'mkdir -p ~/.local/bin'
scp -q server/ccimg server/ccimg-follow "$host":.local/bin/
ssh "$host" bash -s <<'REMOTE'
set -e
chmod +x ~/.local/bin/ccimg ~/.local/bin/ccimg-follow
if ! grep -q "alias claude=ccimg" ~/.zshrc 2>/dev/null; then
  printf '\n# mosh-cc: Claude Code images over mosh (see ~/.local/bin/ccimg)\nalias claude=ccimg\n' >> ~/.zshrc
  echo "已在 ~/.zshrc 加入 alias claude=ccimg"
fi
if ! grep -q "xterm-256color:RGB" ~/.tmux.conf 2>/dev/null; then
  printf '\n# mosh-cc: true colour, so the colour of image cells (the image number) survives\nset -as terminal-features ",xterm-256color:RGB"\n' >> ~/.tmux.conf
  echo "已在 ~/.tmux.conf 打开真彩色"
fi
tmux source-file ~/.tmux.conf 2>/dev/null || true
echo "已安装 ~/.local/bin/ccimg 和 ~/.local/bin/ccimg-follow"
REMOTE
echo "服务器上还需装 inline-images 插件（见 README「安装」第 3 步）"
