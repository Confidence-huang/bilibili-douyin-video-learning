# 视频下载助手 · Windows x64

[下载正式版](https://github.com/Confidence-huang/bilibili-douyin-video-learning/releases/tag/v2.0.0) 后先核对 ZIP 的 SHA256，再完整解压。请保留目录结构，不要直接在压缩软件中运行。Windows 可能提示此安装包没有数字签名。

## 使用与排查

- **仅免登录** 适合不希望启动浏览器的场合。失败后可切换模式，再点“重试失败项”。
- **自动** 在公开路径失败后才尝试 ego lite。**浏览器辅助** 则由用户主动选择。需要已安装且能运行 `ego-browser nodejs` 的 ego lite，支持默认安装目录或 PATH。仅在官方页面自行完成登录或验证，回到助手点击“继续下载”。请勿分享 Cookie。
- **排队下载** 时遇到私密、受保护或不可访问的内容请停止该项。YouTube 可能要求真人验证。若仅免登录失败，可选择浏览器辅助，确认视频能播放后重试。遇到浏览器辅助提示时保持视频页打开，避免拖动进度。
- **保存和重试** 时同名文件自动编号。请给临时音视频和最终成片留出足够空间。画质上限不会提升原视频分辨率。

## 源码运行

检出完整仓库。在 Windows x64 安装 uv、Node.js 和带 libx264 的 FFmpeg（含 ffprobe）。从仓库根目录用 PowerShell 7 运行以下命令。

```powershell
Set-Location desktop
uv sync --locked --managed-python --python 3.12.14
uv run --locked python app.py
uv run --locked python -m unittest -q
node --check capture.mjs
```

## 构建并验证 ZIP

运行下面的命令前确认 Node.js 官方发行目录中有 LICENSE。发布构建采用 Node.js 26.8.1，脚本校验 FFmpeg 压缩包的固定 SHA256。若上游归档变动，重新审查发行来源、协议和校验值。输出目录每次使用新路径。

```powershell
$ff = 'https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-27-12-42/ffmpeg-n8.1.4-49-gaa9f7a5289-win64-gpl-shared-8.1.zip'
$out = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
New-Item -ItemType Directory $out
curl.exe -fsSL $ff -o "$out/ffmpeg.zip"
uv run --locked python build_portable.py "$out/dist" "$out/ffmpeg.zip"
$zip = Get-ChildItem "$out/dist" -Filter '*.zip'
Get-FileHash $zip.FullName -Algorithm SHA256
Expand-Archive $zip.FullName "$out/test"
& "$out/test/$($zip.BaseName)/runtime/python.exe" -B smoke_portable.py
```

打包只读取清单中的源码、共享模块和依赖。启动测试清空第三方 PATH，创建 Qt 窗口、调用 yt-dlp 和 Node.js，再生成并检测一段合成视频。组件许可与源码链接见 [THIRD_PARTY.md](THIRD_PARTY.md)。浏览器和登录资料均不随包分发。
