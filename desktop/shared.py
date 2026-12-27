"""Load the installed Skill scripts in-tree, or their exact copies in the ZIP."""
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
scripts = here / "shared_scripts"
if not scripts.is_dir():
    scripts = here.parent / ".agents" / "skills" / "bilibili-video-learning" / "scripts"
if not (scripts / "video_core.py").is_file():
    raise ImportError("缺少共享下载模块，请解压完整安装包或检出整个仓库。")
sys.path.insert(0, str(scripts))
import douyin_ssr as guest
from douyin_ssr import canonical_url_for_aweme, extract_first_douyin_url, iter_embedded_json, parse_input
from video_core import extract_aweme_id, extract_requested_page, pick_play_url, resolve_page
