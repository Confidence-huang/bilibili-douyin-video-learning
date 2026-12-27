"""Pure link, episode and stream selection shared by the CLI and Windows UI."""
import re
from typing import Any, Dict, Optional

# --- 只要输入显式携带分 P，就必须验证，而不是把错误请求改成 P1 ---
def extract_requested_page(url: str) -> int:
    page_match = re.search(r'[?&]p=([^&#\s]*)', url, flags=re.IGNORECASE)
    if not page_match:
        return 1
    raw_page = page_match.group(1)
    if not raw_page.isdigit() or int(raw_page) < 1:
        raise ValueError(f"Invalid Bilibili page parameter: p={raw_page or '<empty>'}")
    return int(raw_page)


def resolve_page(pages_data, url_or_page):
    """Select the exact page record; return None instead of silently substituting P1."""
    page_num = url_or_page if isinstance(url_or_page, int) else extract_requested_page(url_or_page)
    for page_data in pages_data or []:
        if page_data.get("page") == page_num:
            return page_data
    return None


AWEME_ID_PATTERN = re.compile(r"(?:/video/|modal_id=|aweme_id=|^)(\d{15,25})")

# --- 解析输入里的 aweme_id（接受链接、分享文本或裸 ID） ---
def extract_aweme_id(source: str) -> Optional[str]:
    match = AWEME_ID_PATTERN.search(source or "")
    return match.group(1) if match else None


# --- 从 aweme_detail 挑播放地址（档位优先，其次默认） ---
def pick_play_url(detail: Dict[str, Any], ratio: str = "1080p") -> Dict[str, Any]:
    video = detail.get("video") if isinstance(detail.get("video"), dict) else {}
    by_gear = {}
    for entry in video.get("bit_rate") or []:
        if isinstance(entry, dict) and entry.get("gear_name") and (entry.get("play_addr") or {}).get("url_list"):
            by_gear[str(entry["gear_name"])] = entry["play_addr"]["url_list"][0]
    default_urls = (video.get("play_addr") or {}).get("url_list") or []
    play_url = by_gear.get(ratio) or (default_urls[0] if default_urls else None)
    if not play_url:
        raise RuntimeError("aweme_detail 里没有可用播放地址（可能是图文作品或已删除）")
    return {"play_url": play_url, "ratio": ratio if play_url == by_gear.get(ratio) else "default",
            "available_ratios": sorted(by_gear)}
