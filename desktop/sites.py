"""Parse locally first. Only expand known short links on a worker thread."""
from dataclasses import dataclass, replace
import html
import re
from urllib.parse import urlsplit, urljoin, parse_qs

import requests
from browser import youtube_id, Problem
from shared import (extract_aweme_id, extract_requested_page, parse_input,
                                  resolve_page, extract_first_douyin_url)

BILI = "B 站"
DY = "抖音"
YT = "YouTube"
OTHER = "其他"
BV = r"(?:BV[A-Za-z0-9]{10}|av[0-9]+)"
HTTP = re.compile(r"""https?://[^\s<>"'【】《》，。！、]+""", re.I)
SITES = {BILI: ("b23.tv","bilibili.com"), DY: ("douyin.com","iesdouyin.com"),
         YT: ("youtube.com","youtu.be")}
HEADERS = {"User-Agent":"Mozilla/5.0", "Referer":"https://www.bilibili.com/"}


@dataclass(frozen=True)
class Source:
    site: str
    url: str
    key: str = ""
    part: int = 1
    short: bool = False

    def with_part(self, number):
        if self.site != BILI or not self.key or number < 1:
            raise Problem("分 P 选择无效。")
        return replace(self, part=number, url=f"https://www.bilibili.com/video/{self.key}?p={number}")


def split_input(value):
    result = []
    for line in html.unescape(value).splitlines():
        line = line.strip()
        items = [m.rstrip(")）].,!；;?！") for m in HTTP.findall(line)]
        if not items and re.fullmatch(BV+r"(?:\?p=\d+)?|\d{15,25}",line):
            items = [line]
        for item in items:
            if item not in result:
                result.append(item)
    if not result:
        raise Problem("请粘贴视频链接、分享文字或 BV 号。")
    return result


def site_for(host):
    return next((site for site, names in SITES.items()
                 if any(host == n or host.endswith("."+n) for n in names)), OTHER)


def parse(text):
    if re.fullmatch(BV+r"(?:\?p=\d+)?",text):
        text = "https://www.bilibili.com/video/"+text
    if re.fullmatch(r"\d{15,25}",text):
        text = "https://www.douyin.com/video/"+text
    try:
        u = urlsplit(text)
        host = u.hostname or ""
        site = site_for(host)
        if (not host or u.scheme not in ("http","https") or u.username is not None or
            (site != OTHER and u.port not in (None,80,443)) or
            re.search(r"[\s\\\x00-\x1f]",text)):
            raise ValueError
    except ValueError:
        raise Problem("视频网址不正确，请检查后重试。") from None
    if site == YT:
        key = youtube_id(text)
        if not key:
            raise Problem("请选择一个 YouTube 视频，不支持整个频道。")
        return Source(site,"https://www.youtube.com/watch?v="+key,key)
    if site == BILI:
        try:
            part = extract_requested_page(text)
            if len(parse_qs(u.query,keep_blank_values=True).get("p",[])) > 1:
                raise ValueError
        except ValueError:
            raise Problem("分 P 必须是一个从 1 开始的正整数。") from None
        if host == "b23.tv":
            return Source(site,text,part=part,short=True)
        match = re.fullmatch(r"/video/("+BV+r")/?",u.path)
        if match:
            return Source(site,text,match[1]).with_part(part)
        raise Problem("请粘贴 B 站普通视频链接或 BV / av 号。")
    if site == DY:
        if host == "v.douyin.com":
            return Source(site,text,short=True)
        key = parse_input(extract_first_douyin_url(text) or text)["aweme_id"] or extract_aweme_id(text)
        if not key or not re.fullmatch(r"\d{15,25}",key):
            raise Problem("请使用抖音作品分享链接。")
        return Source(site,"https://www.douyin.com/video/"+key,key)
    return Source(OTHER,text)


def expand(src, check):
    if not src.short:
        return src
    current = src.url
    try:
        for _ in range(5):
            check()
            with requests.get(current,timeout=(5,10),allow_redirects=False,stream=True) as res:
                location = res.headers.get("Location")
            if not location:
                break
            current = urljoin(current,location)
            # Never forward the request outside the short link's platform.
            if site_for(urlsplit(current).hostname or "") != src.site:
                break
            item = parse(current)
            if item.short:
                continue
            if item.site == BILI and "p" in parse_qs(urlsplit(src.url).query):
                return item.with_part(src.part)
            return item
    except (ValueError,requests.RequestException):
        pass
    raise Problem("短链接没有指向可识别的作品，请粘贴完整视频网址。")


def pages(src):
    if src.site != BILI:
        return []
    params = {"bvid":src.key} if src.key.startswith("BV") else {"aid":src.key[2:]}
    try:
        res = requests.get("https://api.bilibili.com/x/player/pagelist",
                           headers=HEADERS,params=params,timeout=(5,10))
        res.raise_for_status()
        data = res.json()
    except (requests.RequestException,ValueError):
        raise Problem("无法读取 B 站分 P 列表，请检查网络后重试。") from None
    if not isinstance(data.get("data"),list) or not data["data"]:
        raise Problem("视频不存在、受限或分 P 暂不可用。")
    if not resolve_page(data["data"],src.part):
        raise Problem(f"视频只有 {len(data['data'])} 个分 P，找不到 P{src.part}。")
    return data["data"]
