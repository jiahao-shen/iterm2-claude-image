#!/usr/bin/env python3
"""mosh-cc watcher: follow the server's image spool over ssh and hand each kitty
graphics command to the iTerm2 tab that runs mosh.

    watch.py HOST ITERM_SESSION_UUID [LOGFILE]

Each whole transmission (the chunks up to m=0) goes to iTerm2 in one inject, so
mosh's own output never lands between its chunks. Reconnects when ssh drops,
and exits when the tab is gone."""
import asyncio
import re
import sys

import iterm2

HOST, SESSION = sys.argv[1], sys.argv[2]
APC = re.compile(rb"\x1b_G([^;\x1b]*)(?:;[^\x1b]*)?\x1b\\")
LOG = None


def log(text):
    if LOG:
        LOG.write(text + "\n")
        LOG.flush()


def quiet(command):
    """The command with q=2: iTerm2 would answer it as typed input, and the answer
    would reach Claude Code's prompt through mosh."""
    control, sep, rest = command[3:].partition(b";")
    if not sep and control.endswith(b"\x1b\\"):
        control, rest = control[:-2], b"\x1b\\"
    parts = [p for p in control.split(b",") if p and not p.startswith(b"q=")]
    if any(p.startswith(b"m=") for p in parts) and not any(p.startswith(b"a=") or p.startswith(b"i=") for p in parts):
        return command  # a continuation chunk: the first chunk's q holds
    parts.append(b"q=2")
    return b"\x1b_G" + b",".join(parts) + (sep + rest if sep else rest)


class TabGone(Exception):
    pass


async def follow(app):
    session = app.get_session_by_id(SESSION)
    if session is None:
        raise TabGone()
    command = "exec ~/.local/bin/ccimg-follow"
    process = await asyncio.create_subprocess_exec(
        "ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=3",
        HOST, command, stdout=asyncio.subprocess.PIPE, stdin=asyncio.subprocess.DEVNULL,
    )
    buf = b""
    group = []
    try:
        while True:
            try:
                data = await asyncio.wait_for(process.stdout.read(65536), timeout=5)
            except asyncio.TimeoutError:
                # nothing came: check that the tab is still there
                if app.get_session_by_id(SESSION) is None:
                    raise TabGone()
                continue
            if not data:
                break
            buf += data
            pos = 0
            for match in APC.finditer(buf):
                pos = match.end()
                group.append(quiet(match.group(0)))
                # a chunked transmission ends with m=0; a lone command has no m
                if b"m=1" not in match.group(1).split(b","):
                    await session.async_inject(b"".join(group))
                    log("inject %d bytes" % sum(len(g) for g in group))
                    group = []
            buf = buf[pos:]
    finally:
        if process.returncode is None:
            process.kill()
        await process.wait()


async def main(connection):
    app = await iterm2.async_get_app(connection)
    delay = 1
    while True:
        try:
            await follow(app)
            delay = 1
        except TabGone:
            log("tab gone, exiting")
            return
        except Exception as problem:
            log("follow failed: %r" % (problem,))
        await asyncio.sleep(delay)
        delay = min(delay * 2, 30)


if __name__ == "__main__":
    if len(sys.argv) > 3:
        LOG = open(sys.argv[3], "a")
    iterm2.run_until_complete(main, retry=True)
