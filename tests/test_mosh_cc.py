"""mosh-cc 的单元测试：python3 tests/test_mosh_cc.py"""
import base64
import importlib.machinery
import importlib.util
import io
import os
import random
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


ccimg = load("ccimg", os.path.join(ROOT, "server", "ccimg"))
PH = "\U0010EEEE̅̅".encode()
APC = b"\x1b_Ga=T,U=1,q=2,f=100,i=5,c=2,r=1,m=1;QUJD\x1b\\" + b"\x1b_Gm=0;REVG\x1b\\"
WRAPPED = ccimg.DCS + APC.replace(b"\x1b", b"\x1b\x1b") + ccimg.ST
STREAM = (b"A\x1b[31mred\x1b[0m " + APC + b"\x1b[38;5;5m" + PH + PH + b"\x1b[39m mid "
          + WRAPPED + b"\x1b[1;38;5;5m" + PH + b" keep\x1b[38;5;5m yellow-text \x1b[38;2;0;0;7m" + PH + b"Z")


def run(parts, seed=1):
    random.seed(seed)
    spool = io.BytesIO()
    flt = ccimg.Filter(spool)
    out = b"".join(flt.feed(p) for p in parts) + flt.flush()
    return out, spool.getvalue(), flt.ids.map


def rgb(n):
    return b"38;2;%d;%d;%d" % (n >> 16, (n >> 8) & 255, n & 255)


def test_renumbering():
    out, spool, ids = run([STREAM])
    n5, n7 = ids[5], ids[7]
    assert b"i=%d" % n5 in spool and b"i=5," not in spool
    assert b"\x1b[" + rgb(n5) + b"m" + PH in out
    assert b"\x1b[1;" + rgb(n5) + b"m" + PH in out
    assert b"\x1b[" + rgb(n7) + b"m" + PH in out
    assert b"\x1b[38;5;5m yellow-text" in out, "颜色不在占位字符前的不改"
    assert b"\x1b[31mred" in out
    assert out.count(b"\x1bPtmux;") == 1


def test_random_splits():
    reference = run([STREAM])
    for _ in range(500):
        cuts = sorted(random.sample(range(1, len(STREAM)), random.randint(0, 15)))
        parts = [STREAM[i:j] for i, j in zip([0] + cuts, cuts + [len(STREAM)])]
        assert run(parts)[:2] == reference[:2]


def test_inline_file():
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as handle:
        data = os.urandom(20000)
        handle.write(data)
    try:
        command = b"\x1b_Ga=T,U=1,q=1,f=100,t=f,i=7,c=50,r=22;" + base64.b64encode(handle.name.encode()) + b"\x1b\\"
        out = ccimg.inline(command)
        assert b"t=f" not in out and out.count(b"\x1b_G") > 1
        payload = b"".join(part.split(b";", 1)[1][:-2] for part in out.split(b"\x1b_G")[1:])
        assert base64.b64decode(payload) == data
    finally:
        os.unlink(handle.name)


def test_quiet():
    sys.argv = ["watch.py", "host", "session"]
    try:
        watch = load("watch", os.path.join(ROOT, "mac", "watch.py"))
    except ImportError:
        print("  （跳过：没有 iterm2 模块）")
        return
    assert watch.quiet(b"\x1b_Ga=T,q=1,i=7,m=1;QUJD\x1b\\") == b"\x1b_Ga=T,i=7,m=1,q=2;QUJD\x1b\\"
    assert watch.quiet(b"\x1b_Gm=0;REVG\x1b\\") == b"\x1b_Gm=0;REVG\x1b\\"
    assert watch.quiet(b"\x1b_Ga=d,d=I,i=7\x1b\\") == b"\x1b_Ga=d,d=I,i=7,q=2\x1b\\"


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("通过", name)
