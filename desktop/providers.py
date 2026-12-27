"""Public media choices, obtained either anonymously or in the app browser."""
from dataclasses import dataclass
from urllib.parse import urlsplit
import time
import requests
from browser import Problem
from shared import guest
from sites import BILI, DY, YT, HEADERS
from shared import iter_embedded_json, canonical_url_for_aweme, pick_play_url


class Restricted(Problem):
    """Stop on explicit access limits. Don't switch downloaders."""


@dataclass
class Rendition:
    size: int
    url: str
    sound: str = ""


@dataclass
class Media:
    title: str
    duration: float
    options: list

    def choose(self, cap):
        if not self.options:
            raise Problem("此页面没有可保存的清晰度。")
        return max((o for o in self.options if not cap or o.size <= cap),
                   key=lambda x:x.size,default=min(self.options,key=lambda x:x.size))


def valid_cdn(url, site):
    host = urlsplit(url).hostname or ""
    allowed = ("douyinvod.com","douyin.com","douyinpic.com","bytecdn.cn","byteoversea.com",
               "zjcdn.com","iesdouyin.com","snssdk.com","amemv.com","byteimg.com") if site == DY else (
               "bilivideo.com","bilivideo.cn","bilibili.com","mcdn.bilivideo.cn","akamaized.net")
    return url.startswith("https://") and any(host == h or host.endswith("."+h) for h in allowed)


def dy_media(detail, key):
    if str(detail.get("aweme_id")) != key:
        raise Problem("网页作品编号不符，已拒绝保存推荐或占位视频。")
    video = detail.get("video") or {}
    if detail.get("is_ads") or video.get("is_drm") or detail.get("is_private"):
        raise Restricted("作品不可公开访问或受到保护。")
    seconds = (video.get("duration") or detail.get("duration") or 0) / 1000
    if not seconds:
        raise Problem("未能确认抖音作品时长。")
    choices = {}
    def add(item, url):
        width = item.get("width") or video.get("width") or 0
        height = item.get("height") or video.get("height") or 0
        size = min(width,height)
        if size and valid_cdn(url,DY):
            choices.setdefault(size,Rendition(size,url))
    for variant in video.get("bit_rate") or []:
        addr = variant.get("play_addr") or {}
        if not addr.get("url_list") or variant.get("is_h265") and variant.get("is_bytevc1"):
            continue
        gear = variant.get("gear_name")
        url = pick_play_url(detail,gear)["play_url"] if gear else addr["url_list"][0]
        add(addr,url)
    for addr in [video.get("play_addr") or {},video.get("download_addr") or {}]:
        for url in addr.get("url_list") or []:
            add(addr,url)
    if not choices:
        raise Problem("未找到可用的抖音视频流，请确认作品可以正常播放。")
    return Media(detail.get("desc") or "抖音 "+key,seconds,list(choices.values()))


def dy_public(source, cap=0, check=lambda:None, inspect=False):
    """Use the upstream guest-only transport before yt-dlp or the optional browser."""
    check()
    try:
        with guest.create_public_session(guest.get_ttwid()) as visitor:
            check()
            res = visitor.get(canonical_url_for_aweme(source.key),timeout=(5,12))
            if res.status_code == 429:
                raise Restricted("平台要求稍后再试。")
            res.raise_for_status()
            page = guest.decode_html(res)
            # Don't pick an unrelated recommendation or preview on a missing work page.
            match = None
            for payload in iter_embedded_json(page):
                if not isinstance(payload,dict):
                    continue
                for block in (payload.get("loaderData") or {}).values():
                    if not isinstance(block,dict):
                        continue
                    box = block.get("videoInfoRes") or {}
                    records = box.get("item_list") or [box.get("aweme_detail")]
                    for item in records:
                        if item and str(item.get("aweme_id"))==source.key:
                            match = item
                            break
            if not match:
                raise Problem("分享页没有提供对应作品，请确认作品可公开播放。")
            if match.get("is_private") or match.get("is_ads") or (match.get("video") or {}).get("is_drm"):
                raise Restricted("该作品不可公开保存。")
            video = match.get("video") or {}
            token = guest.find_video_token_in_json(video)
            if not token:
                raise Problem("分享页未提供播放信息。")
            meta = guest.extract_page_metadata(page)
            title = match.get("desc") or meta["title"] or "抖音 "+source.key
            seconds = (video.get("duration") or match.get("duration") or 0)/1000
            if not seconds:
                raise Problem("未能确认正片时长。")
            check()
            # Avoid passing an anonymous session identifier to third-party CDN hosts.
            visitor.headers.pop("Cookie",None)
            visitor.cookies.clear()
            if inspect:
                rows = guest.probe_play_ratios(token,visitor,[])
                choices = [Rendition(int(r["ratio"][:-1]),r["final_url"]) for r in rows
                           if r["ok"] and r["is_distinct"] and valid_cdn(r["final_url"],DY)]
            else:
                target = next((r for r in guest.RATIOS if not cap or int(r[:-1])<=cap),guest.RATIOS[-1])
                selected = guest.choose_play_url(token,target,False,visitor,[])
                choices = [Rendition(int(selected["ratio"][:-1]),selected["probe"]["final_url"])]
            if not choices:
                raise Problem("没有可用的公开画质。")
            return Media(title,seconds,choices)
    except (requests.RequestException,RuntimeError,ValueError,AttributeError,TypeError):
        raise Problem("抖音匿名分享页暂时不可用。") from None


def bili_media(data, title):
    if not isinstance(data,dict) or data.get("is_preview") or data.get("is_drm"):
        raise Restricted("该视频是试看或受保护内容。")
    dash = data.get("dash") or {}
    options = {}
    def uri(item):
        return item.get("baseUrl") or item.get("base_url") or ""
    sound = max((x for x in dash.get("audio") or [] if valid_cdn(uri(x),BILI)),
                key=lambda x:x.get("bandwidth",0),default=None)
    for item in dash.get("video") or []:
        if not sound or not valid_cdn(uri(item),BILI) or item.get("drm"):
            continue
        size = min(item.get("width") or 0,item.get("height") or 0)
        if size and (size not in options or item.get("codecid")==7):
            options[size] = Rendition(size,uri(item),uri(sound))
    duration = (data.get("timelength") or 0)/1000 or dash.get("duration")
    if not duration or not options:
        raise Problem("页面没有提供完整音视频，请确认分 P 可播放。")
    return Media(title,duration,list(options.values()))


def transfer(src, info, folder, cap, update, check):
    choice = info.choose(cap)
    urls = [choice.url] + ([choice.sound] if choice.sound else [])
    streams = []
    for index, url in enumerate(urls):
        check()
        if not valid_cdn(url,src.site):
            raise Problem("媒体地址与视频平台不符。")
        dest = folder/("track"+str(index)+"-"+str(time.time_ns()))
        try:
            with requests.get(url,headers={**HEADERS,"Referer":src.url},stream=True,timeout=(8,20)) as res:
                if res.status_code==429:
                    raise Restricted("平台访问过于频繁，请稍后重试。")
                if res.status_code not in (200,206) or not valid_cdn(res.url,src.site):
                    raise Problem(f"媒体服务器没有提供文件（HTTP {res.status_code}）。")
                total = int(res.headers.get("Content-Length") or 0)
                if res.status_code==206 and not res.headers.get("Content-Range","").startswith("bytes 0-"):
                    raise Problem("服务器只返回部分视频。")
                written, last = 0, -1
                with dest.open("xb") as f:
                    for part in res.iter_content(256*1024):
                        check()
                        f.write(part)
                        written += len(part)
                        percent = int(85*(index+(written/total if total else 0))/len(urls))
                        if percent != last:
                            update(2+min(85,percent),f"{src.site}  ·  正在下载  {written/1048576:.1f} MB")
                            last = percent
                if not written or total and written != total:
                    raise Problem("媒体传输不完整。")
        except requests.RequestException:
            raise Problem("媒体传输中断，请检查网络。") from None
        streams.append(dest)
    return info.title,info.duration,streams[0],streams[1] if choice.sound else None
