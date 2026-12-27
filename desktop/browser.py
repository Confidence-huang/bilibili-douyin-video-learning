"""Browser-assisted downloads for one plain YouTube video at a time."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.parse import urlsplit, parse_qs
import uuid

ROOT = Path(__file__).resolve().parent
BIN = ROOT / "bin"
NODE = Path.home() / ".local" / "opt"
EGO = Path.home() / ".local/share/ego/active_version_dir/ego-browser.exe"
NO_WINDOW = subprocess.CREATE_NO_WINDOW


class Problem(Exception):
    """Safe, user-facing error."""


class Cancelled(Problem):
    pass


def executable(name):
    paths = [BIN / (name + ".exe")]
    if name == "ego-browser":
        paths.insert(0, EGO)
    if name == "node":
        paths.extend(sorted(NODE.glob("node-v*-win-x64/node.exe"), reverse=True))
    for path in paths:
        if path.is_file():
            return str(path)
    found = shutil.which(name + ".exe")
    if not found:
        if name == "ego-browser":
            raise Problem("浏览器辅助需要 ego lite。请安装并打开后重试，或使用仅免登录模式。")
        raise Problem(f"找不到 {name}，请检查本机安装。")
    return found


def youtube_id(url):
    u = urlsplit(url)
    segments = u.path.strip("/").split("/")
    if u.hostname in ("youtu.be", "www.youtu.be"):
        key = segments[0]
    elif u.hostname in ("www.youtube.com", "m.youtube.com", "youtube.com", "music.youtube.com"):
        if segments[0] == "watch":
            key = parse_qs(u.query).get("v", [""])[0]
        elif len(segments) == 2 and segments[0] in ("shorts", "embed", "live"):
            key = segments[1]
        else:
            return None
    else:
        return None
    return key if re.fullmatch(r"[-_A-Za-z0-9]{11}", key) else None


def call_browser(job):
    module = (ROOT / "capture.mjs").as_uri()
    js = f'const m=await import("{module}");await m.run({json.dumps(job,ensure_ascii=True)})'
    try:
        result = subprocess.run([executable("ego-browser"), "nodejs", "-e", js],
                                capture_output=True, timeout=65, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise Problem("浏览器响应超时。请检查网络，打开 ego lite 后重试。")
    for line in (result.stdout + b"\n" + result.stderr).decode("utf8", "replace").splitlines():
        if line.startswith("DESK_RESULT ") and not result.returncode:
            return json.loads(line.removeprefix("DESK_RESULT "))
    raise Problem("浏览器连接中断。请确认 ego lite 正在运行，下载时保留视频页。")


def capture(key, folder, update, check, confirm):
    if not key:
        raise Problem("浏览器辅助仅支持 YouTube 单个视频链接。")
    job = dict(name="VideoDesk-" + uuid.uuid4().hex[:12], id=key,
               folder=folder.as_posix(), action="open")
    messages = {
        "protected": "无法保存直播或加密视频。",
        "switch": "检测到广告、画质或视频切换。请等广告结束并保持画质稳定后重试。",
        "seek": "视频没有从头加载。请从开头播放后重试。",
        "limit": "浏览器传输过慢。请检查磁盘空间后重试。",
        "format": "此播放页没有可合并的普通音视频轨。",
    }
    update(1, "正在打开 ego lite…")
    try:
        while True:
            check()
            info = call_browser(job)
            if info.get("error"):
                raise Problem(messages[info["error"]])
            job["label"] = info["label"]
            if not info.get("wait"):
                break
            confirm()
            job["action"] = "resume"
        duration = info["duration"]
        if not duration or duration <= 0:
            raise Problem("没有可用的视频时长。")
        job.update(duration=duration, action="read" if info.get("attached") else "start")
        update(2, "正在从头读取视频，请不要拖动进度或关闭网页。")
        progress, changed = -1, time.monotonic()
        for i in range(100000):
            check()
            job["sequence"] = i
            status = call_browser(job)
            job["action"] = "read"
            check()
            if status.get("error"):
                raise Problem(messages[status["error"]])
            for part in status["parts"]:
                kind = part["kind"]
                if kind not in ("video", "audio"):
                    raise Problem("媒体类型不受支持。")
                chunk = folder / f"{i}-{kind}"
                if chunk.stat().st_size != part["size"]:
                    raise Problem("分段未传输完整，请重试。")
                with chunk.open("rb") as source, (folder / kind).open("ab") as out:
                    shutil.copyfileobj(source, out)
                chunk.unlink()
            position = status["position"]
            if position > progress:
                progress, changed = position, time.monotonic()
            if time.monotonic() - changed > 90:
                raise Problem("播放停止超过 90 秒，请确认网页能正常播放后重试。")
            height = status.get("height") or 0
            update(min(88, int(position / duration * 86) + 2),
                   f"浏览器辅助  ·  {height}p  ·  请保持视频页打开" if height else "正在加载视频…")
            if status.get("done"):
                return info["title"] or key, duration, folder / "video", folder / "audio"
        raise Problem("视频过长。")
    finally:
        try:
            call_browser(dict(name=job["name"], action="finish"))
        except (Problem, OSError):
            pass  # A closed page must not invalidate already verified chunks.
