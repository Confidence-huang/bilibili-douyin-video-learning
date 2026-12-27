"""Download to a private staging directory. Publish only complete media."""
from pathlib import Path
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
from sites import BILI, DY, YT, OTHER, parse, expand, pages, resolve_page
from native import assist
from providers import transfer, dy_public, Restricted
from browser import capture, executable, Problem, Cancelled, NO_WINDOW


def clean_name(title):
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f\u202a-\u202e\u2066-\u2069]', " ", title)
    title = " ".join(title.split())[:90].strip(" .") or "视频"
    if re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", title, re.I):
        title = "_" + title
    return title


def publish(file, directory, name):
    # Windows rename refuses existing destinations, including a concurrent save.
    for index in range(10000):
        suffix = f" ({index})" if index else ""
        dest = directory / (clean_name(name) + suffix + ".mp4")
        if dest.exists():
            continue
        try:
            file.rename(dest)
            return dest
        except FileExistsError:
            continue
    raise Problem("同名文件过多，请换一个文件夹。")


def command(args, check, on_line=None, stdin=None):
    check()
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    with subprocess.Popen(args, env=env, creationflags=NO_WINDOW, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as process:
        lines = queue.Queue()
        def reader():
            for line in process.stdout:
                lines.put(line.decode("utf8", "replace").strip())
            lines.put(None)
        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        try:
            if stdin:
                process.stdin.write(stdin.encode("utf8"))
            process.stdin.close()
            while True:
                check()
                try:
                    line = lines.get(timeout=0.25)
                except queue.Empty:
                    continue
                if line is None:
                    break
                if on_line:
                    on_line(line)
            return process.wait()
        finally:
            if process.poll() is None:
                subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/taskkill.exe"), "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, creationflags=NO_WINDOW)
                if process.poll() is None:
                    process.kill()
            thread.join(timeout=3)


def direct(url, cap, folder, update, check):
    update(1, "正在读取视频信息…")
    meta = {}
    progress = {}
    failures = []
    def parse(line):
        if "ERROR:" in line:
            failures.append(describe_failure(line))
        if line.startswith("META "):
            meta.update(json.loads(line[5:]))
        if line.startswith("DATA "):
            fields = line.split()
            if len(fields) >= 3 and fields[2].endswith("%"):
                try:
                    progress[fields[1]] = min(100, float(fields[2][:-1]))
                except ValueError:
                    return
                total = max(1, len(str(meta.get("format_id")).split("+")), len(progress))
                update(2 + int(sum(progress.values()) * .85 / total), "正在下载视频…")
    fmt = "bv+ba/b/bv"
    python = Path(sys.executable).with_name("python.exe")
    args = [str(python), "-m", "yt_dlp", "--ignore-config", "--no-playlist",
            "--no-cache-dir", "--no-overwrites", "--no-simulate", "--quiet",
            "--no-warnings", "--newline", "--progress", "--no-colors",
            "--socket-timeout", "15", "--retries", "2", "--extractor-retries", "1",
            "--match-filter", "!is_live & !is_upcoming", "--max-downloads", "1",
            "--ffmpeg-location", executable("ffmpeg"), "--js-runtimes", "node:"+executable("node"),
            "--print", "before_dl:META %(.{title,duration,format_id})j",
            "--progress-template", "download:DATA %(info.format_id)s %(progress._percent_str)s",
            "--merge-output-format", "mkv", "-f", fmt, "-S", f"res:{cap}" if cap else "res", "-o", str(folder / "source.%(ext)s"),
            "-a", "-"]
    code = command(args, check, parse, url + "\n")
    files = [f for f in folder.glob("source.*") if f.suffix not in (".part", ".ytdl")]
    if code not in (0, 101) or len(files) != 1 or not meta:
        raise failures[-1] if failures else Problem("无法取得完整视频，请检查链接。")
    return meta.get("title") or "视频", meta.get("duration"), files[0], None


def probe(path, check):
    lines = []
    rc = command([executable("ffprobe"), "-v", "error", "-show_entries",
                  "stream=codec_type,codec_name,width,height,duration:format=duration",
                  "-of", "json", str(path)], check, lines.append)
    if rc:
        raise Problem("无法读取媒体，可能是视频格式不支持或下载不完整。")
    return json.loads("".join(lines))


def output_resolution(source, video, cap, check):
    # A browser can switch renditions without changing its codec or the MP4 header.
    # Sample decoded keyframes so the beginning isn't mistaken for the whole file.
    heights = {min(video.get("width",video["height"]), video["height"])}
    def record(line):
        values = [int(x) for x in line.split(",")[:2] if x.isdigit() and int(x)>0]
        if values:
            heights.add(min(values))
    args = [executable("ffprobe"), "-v", "error", "-select_streams", "v:0",
            "-skip_frame", "nokey", "-show_frames", "-show_entries", "frame=width,height",
            "-of", "csv=p=0", str(source)]
    if command(args, check, record):
        raise Problem("无法检查画质，视频数据可能不完整。")
    height = min(heights)
    if cap:
        height = min(height, cap)
    return height if len(heights) > 1 or height < min(video.get("width",video["height"]),video["height"]) else None


def package(media, cap, folder, update, check):
    title, duration, source, audio = media
    update(89, "正在检查音视频轨道…")
    streams = probe(source, check)["streams"]
    video = next((s for s in streams if s["codec_type"] == "video"), None)
    if not video:
        raise Problem("没有读取到画面，请重新下载。")
    has_audio = bool(audio) or any(s["codec_type"] == "audio" for s in streams)
    scale_to = output_resolution(source, video, cap, check)
    output = folder / "complete.mp4"
    args = [executable("ffmpeg"), "-v", "error", "-nostdin", "-n", "-xerror", "-i", str(source)]
    if audio:
        args += ["-i", str(audio)]
    args += ["-map", "0:v:0"]
    if has_audio:
        args += ["-map", "1:a:0" if audio else "0:a:0", "-c:a", "aac", "-b:a", "160k"]
    if scale_to or video["codec_name"] not in ("av1", "h264", "hevc", "vp9"):
        if scale_to:
            dims = f"{scale_to}:-2" if video["width"] < video["height"] else f"-2:{scale_to}"
            args += ["-vf", f"scale={dims},setsar=1"]
        args += ["-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p"]
    else:
        args += ["-c:v", "copy"]
    args += ["-movflags", "+faststart", "-progress", "pipe:1", str(output)]
    def progress(line):
        if line.startswith("out_time_us=") and line[12:].isdigit() and duration:
            update(90 + min(7, int(int(line[12:])*7/1e6/duration)), "正在生成 MP4…")
    if command(args, check, progress):
        raise Problem("合并失败。请检查可用空间、视频格式或画质是否发生变化。")
    update(98, "正在核对成片时长…")
    data = probe(output, check)
    seconds = float(data["format"]["duration"])
    expected = {"video", "audio"} if has_audio else {"video"}
    tracks = {s["codec_type"]:s for s in data["streams"]}
    if not expected.issubset(tracks) or seconds <= 0 or (
        duration and abs(seconds - duration) > 1
    ) or any(abs(float(tracks[k].get("duration", 0))-seconds)>1 for k in expected):
        raise Problem("音视频时长不完整，未保存残片。请重新下载。")
    check()
    return output, title, min(tracks["video"]["width"], tracks["video"]["height"])


def describe_failure(message):
    line = message.lower()
    if "private video" in line or "members-only" in line or "drm protected" in line:
        return Restricted("视频不公开或受到保护。")
    if "429" in line or "too many requests" in line:
        return Restricted("访问太频繁，请稍后再试。")
    if any(word in line for word in ("cookie","sign in","403","412","not a bot","login","captcha")):
        return Problem("平台要求验证或拒绝匿名访问，可用浏览器辅助。")
    if any(word in line for word in ("timed out","network","connection","certificate","ssl","resolve host")):
        return Problem("网络连接失败，请检查网络后重试。")
    if "unsupported url" in line:
        return Problem("不支持这个网址，请粘贴原视频的网页链接。")
    if "requested format" in line:
        return Problem("所选清晰度暂不可用，请选择自动画质。")
    if "not available" in line or "unavailable" in line:
        return Problem("视频暂不可用，可能已删除或访问受限。")
    return Problem("直接下载失败，请确认视频可以正常播放。")


def inspect_source(url, check):
    """Lightweight, anonymous only. No browser is launched merely to fill a dropdown."""
    check()
    src = expand(parse(url),check)
    parts = pages(src)
    if src.site==DY:
        try:
            choices = dy_public(src,check=check,inspect=True).options
            return src,parts,sorted({o.size for o in choices},reverse=True),"抖音提供的是请求档位，实际分辨率以成片为准。"
        except (Restricted,Cancelled):
            raise
        except Problem:
            check()
    rows = []
    failures = []
    def line(value):
        if value.startswith("FMT "):
            rows.extend(json.loads(value[4:]))
        elif "ERROR:" in value:
            failures.append(describe_failure(value))
    args = [str(Path(sys.executable).with_name("python.exe")), "-m","yt_dlp",
            "--ignore-config","--no-playlist","--no-cache-dir","--simulate","--quiet",
            "--no-warnings","--socket-timeout","10","--retries","0","--extractor-retries","0",
            "--js-runtimes","node:"+executable("node"),"--print",
            "FMT %(formats.:.{width,height,vcodec,has_drm})j","-a","-"]
    code = command(args,check,line,src.url+"\n")
    sizes = sorted({min(x["width"],x["height"]) for x in rows if x.get("vcodec")!="none"
                    and x.get("width") and x.get("height") and not x.get("has_drm")},reverse=True)
    if code and not failures and not sizes:
        failures.append(Problem("当前链接未提供公开清晰度列表。"))
    note = str(failures[-1]) if failures and not sizes else ""
    if not sizes and not note:
        note = "网页没有公开画质列表，可直接尝试下载。"
    return src,parts,sizes,note


def download(url, directory, mode, cap, update, check, confirm):
    check()
    if not directory.is_dir():
        raise Problem("保存目录不存在，请重新选择文件夹。")
    src = expand(parse(url),check)
    record = resolve_page(pages(src),src.part) if src.site==BILI else None
    if mode=="browser" and src.site==OTHER:
        raise Problem("此网站仅支持直接下载。")
    with tempfile.TemporaryDirectory(prefix=".videodesk-",dir=directory,ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        media = None
        if mode != "browser":
            if src.site==DY:
                try:
                    update(1,"正在读取抖音公开分享页…")
                    media = transfer(src,dy_public(src,cap,check),folder,cap,update,check)
                except (Cancelled,Restricted):
                    raise
                except Problem:
                    check()
            if media is None:
                try:
                    media = direct(src.url,cap,folder,update,check)
                except (Cancelled,Restricted):
                    raise
                except Problem as exc:
                    if mode!="auto" or src.site==OTHER:
                        raise
                    update(1,str(exc))
        if media is None:
            check()
            if src.site==YT:
                media = capture(src.key,folder,update,check,confirm)
            else:
                descriptor = assist(src,record,update,check,confirm)
                media = transfer(src,descriptor,folder,cap,update,check)
        title,duration,video,audio = media
        if record:
            if duration and record.get("duration") and abs(duration-record["duration"])>2:
                raise Problem("实际时长和所选分 P 不符，已停止保存。")
            if src.part>1:
                title=f"P{src.part:02d} {record['part']} - {title}"
        file,title,height = package((title,duration,video,audio),cap,folder,update,check)
        check()
        return publish(file,directory,title),height
