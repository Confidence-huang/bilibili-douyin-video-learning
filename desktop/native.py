"""One ego lite visit for a missing public media descriptor. No cookie export."""
import uuid
from browser import call_browser,Problem
from sites import BILI,DY
from providers import dy_media,bili_media,Restricted


def assist(src,record,update,check,confirm):
    job = dict(name="VideoDesk-"+uuid.uuid4().hex[:12],action="open",
               platform="dy" if src.site == DY else "bili", id=src.key,
               part=src.part,cid=str(record["cid"]) if record else "")
    update(1,"公开下载不可用，正在请求 ego lite 辅助…")
    try:
        while True:
            check()
            result=call_browser(job)
            check()
            if result.get("error")=="restricted":
                raise Restricted("作品不公开、不可用或受到保护，已停止下载。")
            if result.get("error"):
                raise Problem("浏览器没有找到对应视频，请确认链接、分 P 和访问权限。")
            if result.get("wait"):
                if not confirm:
                    raise Problem("请在 ego lite 中确认作品可播放。")
                confirm()
                job.update(action="resume",label=result["label"])
                continue
            if src.site == DY:
                return dy_media(result["detail"],src.key)
            return bili_media(result["data"],result["title"])
    except Exception:
        try:
            call_browser(dict(name=job["name"],action="finish"))
        except (Problem,OSError):
            pass
        raise
