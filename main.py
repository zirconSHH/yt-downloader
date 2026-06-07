"""
YouTube 视频下载器 - 主程序
基于 Flask Web UI + yt-dlp
"""
import os
import sys
import threading
import json
import re
import subprocess
import shutil
import urllib.request
import zipfile
import tempfile
from pathlib import Path

from flask import Flask, render_template, request, jsonify

# ============================================================
# 配置
# ============================================================
app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR = os.path.join(BASE_DIR, "downloads")
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
BIN_DIR = os.path.join(BASE_DIR, "bin")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
os.makedirs(BIN_DIR, exist_ok=True)

# ---------- 查找 yt-dlp 可执行文件 ----------
# 优先使用本地的 bin/yt-dlp.exe，其次使用系统 PATH 中的
_YTDLP_PATH = os.path.join(BIN_DIR, "yt-dlp.exe")
if not os.path.exists(_YTDLP_PATH):
    _YTDLP_PATH = os.path.join(BIN_DIR, "yt-dlp")
if not os.path.exists(_YTDLP_PATH):
    _YTDLP_PATH = "yt-dlp"  # 回退到系统 PATH
print(f"[启动] yt-dlp 路径: {_YTDLP_PATH}")
# -------------------------------------------


# ============================================================
# JavaScript 运行时检测与自动安装
# ============================================================
def _find_js_runtime():
    """检测系统中可用的 JavaScript 运行时"""
    # 检查 bun
    bun_path = shutil.which("bun") or shutil.which("bun.exe")
    if bun_path:
        return ("bun", bun_path)
    # 检查 node（要求版本 >= 22.0.0）
    node_path = shutil.which("node") or shutil.which("node.exe")
    if node_path:
        try:
            ver = subprocess.run([node_path, "--version"], capture_output=True, text=True, timeout=5)
            if ver.returncode == 0:
                ver_str = ver.stdout.strip().lstrip("v")
                major = int(ver_str.split(".")[0])
                if major >= 22:
                    return ("node", node_path)
                else:
                    print(f"[启动] Node.js 版本过低 ({ver.stdout.strip()})，需要 >= 22.0.0")
        except:
            pass
    # 检查 deno
    deno_path = shutil.which("deno") or shutil.which("deno.exe")
    if deno_path:
        return ("deno", deno_path)
    # 检查本地 bin/ 中的 bun
    local_bun = os.path.join(BIN_DIR, "bun.exe")
    if os.path.exists(local_bun):
        return ("bun", local_bun)
    local_bun = os.path.join(BIN_DIR, "bun")
    if os.path.exists(local_bun):
        return ("bun", local_bun)
    return (None, None)


def _download_bun():
    """自动下载 Bun 到 bin/ 目录"""
    print("[Bun] 正在自动下载 Bun JavaScript 运行时...")
    print("[Bun] 下载地址: https://github.com/oven-sh/bun/releases/latest/download/bun-windows-x64.zip")

    url = "https://github.com/oven-sh/bun/releases/latest/download/bun-windows-x64.zip"
    zip_path = os.path.join(BIN_DIR, "bun.zip")
    bun_exe = os.path.join(BIN_DIR, "bun.exe")

    try:
        # 下载
        print("[Bun] 正在下载 (~40MB)...")
        urllib.request.urlretrieve(url, zip_path)
        print("[Bun] 下载完成，正在解压...")

        # 解压
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extract("bun.exe", BIN_DIR)

        os.remove(zip_path)

        if os.path.exists(bun_exe):
            os.chmod(bun_exe, 0o755)
            print(f"[Bun] 安装成功: {bun_exe}")
            return bun_exe
        else:
            print("[Bun] 解压后未找到 bun.exe")
            return None
    except Exception as e:
        print(f"[Bun] 自动安装失败: {e}")
        # 清理
        if os.path.exists(zip_path):
            os.remove(zip_path)
        return None


def _ensure_js_runtime():
    """确保有 JavaScript 运行时可用，返回 (名称, 路径)"""
    name, path = _find_js_runtime()
    if name:
        print(f"[启动] JavaScript 运行时: {name} ({path})")
        return (name, path)

    print("[启动] 未检测到 JavaScript 运行时，正在尝试自动安装 Bun...")
    path = _download_bun()
    if path:
        print("[启动] Bun 安装成功，可用于解决 YouTube n-challenge")
        return ("bun", path)

    print("[警告] 自动安装 Bun 失败！")
    print("[警告] 无法下载 YouTube 视频格式信息，请手动安装:")
    print("[警告]   方式1: 安装 Node.js https://nodejs.org/")
    print("[警告]   方式2: 安装 Bun https://bun.sh/")
    return (None, None)


# 启动时自动检测/安装 JS 运行时
_JS_RUNTIME, _JS_RUNTIME_PATH = _ensure_js_runtime()

# 如果找到了 JS 运行时，将其添加到 PATH 环境变量，让 yt-dlp 能找到它
if _JS_RUNTIME_PATH:
    _js_dir = os.path.dirname(_JS_RUNTIME_PATH)
    current_path = os.environ.get("PATH", "")
    if _js_dir not in current_path:
        os.environ["PATH"] = _js_dir + os.pathsep + current_path
        print(f"[启动] 已添加 {_js_dir} 到 PATH")
# ============================================================

# ---------- 全局配置（从本地文件加载） ----------
current_proxy = ""
current_cookies_browser = ""
# ------------------------------------------------

# 支持的浏览器列表（用于前端展示）
SUPPORTED_BROWSERS = [
    "chrome", "chromium", "edge", "firefox",
    "brave", "opera", "safari", "vivaldi", "whale"
]


def _load_config():
    """从本地 JSON 文件加载配置"""
    global current_proxy, current_cookies_browser
    try:
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            current_proxy = cfg.get("proxy", "")
            current_cookies_browser = cfg.get("cookies_browser", "")
            print(f"[配置] 已加载: proxy={'是' if current_proxy else '否'}, cookies={'是' if current_cookies_browser else '否'}")
    except Exception as e:
        print(f"[配置] 加载失败: {e}")


def _save_config():
    """保存配置到本地 JSON 文件"""
    try:
        cfg = {
            "proxy": current_proxy,
            "cookies_browser": current_cookies_browser,
        }
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[配置] 保存失败: {e}")


# 启动时加载配置
_load_config()


# ============================================================
# yt-dlp 核心功能
# ============================================================
def _build_extra_args():
    """构建代理、cookies、JS 运行时等额外命令行参数"""
    args = []
    if current_proxy:
        args.extend(["--proxy", current_proxy])
    if current_cookies_browser:
        args.extend(["--cookies-from-browser", current_cookies_browser])

    # 如果有 JS 运行时，显式指定给 yt-dlp
    if _JS_RUNTIME == "node":
        args.extend(["--js-runtimes", "node"])
    elif _JS_RUNTIME == "bun":
        args.extend(["--js-runtimes", "bun"])
    elif _JS_RUNTIME == "deno":
        args.extend(["--js-runtimes", "deno"])

    return args


def _format_sort_key(f):
    """生成格式排序键值，质量好的在前"""
    res = f.get("resolution", "")
    fps = 0
    height = 0
    if "x" in res:
        try:
            height = int(res.split("x")[1])
        except:
            pass
    note = str(f.get("format", ""))
    import re as _re
    m = _re.search(r"(\d+)p(\d+)", note)
    if m:
        fps = int(m.group(2))
    has_video = f.get("vcodec", "none") != "none"
    has_audio = f.get("acodec", "none") != "none"
    is_combo = has_video and has_audio
    return (-height, -fps, 0 if is_combo else 1)


def get_video_info(url):
    """获取视频信息（标题、时长、可用格式等）"""
    try:
        cmd = [
            _YTDLP_PATH,
            "--no-check-formats",  # 避免 n-challenge 导致的格式检查失败
            "--dump-json",
            "--no-playlist",  # 默认只获取单个视频
        ]
        cmd.extend(_build_extra_args())
        cmd.append(url)
        print(f"[调试] 执行命令: {' '.join(cmd)}")
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace"
        )
        print(f"[调试] 返回码: {result.returncode}")
        if result.stderr:
            print(f"[调试] stderr:\n{result.stderr[:2000]}")
        print(f"[调试] stdout (前500字符):\n{result.stdout[:500]}")
        if result.returncode != 0:
            return {"error": result.stderr.strip()}

        info = json.loads(result.stdout)

        # 提取有用的格式信息
        formats = []
        seen = set()
        for f in info.get("formats", []):
            format_note = f.get("format_note") or f.get("quality") or ""
            ext = f.get("ext", "")
            format_id = f.get("format_id", "")

            # 跳过不需要的原始/垃圾格式
            if format_id in ("none",):
                continue

            # 跳过 storyboard（缩略图）格式
            if isinstance(format_note, str) and "storyboard" in format_note.lower():
                continue

            # 用 format_id 去重，确保每个格式只出现一次
            if format_id in seen:
                continue
            seen.add(format_id)

            # 如果没有 format_note，用 format_id 代替
            display_name = format_note if format_note else format_id

            formats.append({
                "id": format_id,
                "format": display_name,
                "ext": ext,
                "filesize": f.get("filesize") or f.get("filesize_approx"),
                "resolution": f.get("resolution", ""),
                "vcodec": f.get("vcodec", "none"),
                "acodec": f.get("acodec", "none"),
            })

        # 按质量排序：高分辨率、高帧率在前
        formats.sort(key=_format_sort_key)

        return {
            "title": info.get("title", "未知标题"),
            "duration": info.get("duration", 0),
            "uploader": info.get("uploader", "未知"),
            "thumbnail": info.get("thumbnail", ""),
            "webpage_url": info.get("webpage_url", url),
            "formats": formats,
            "format_note": info.get("format_note", ""),
        }
    except subprocess.TimeoutExpired:
        return {"error": "获取信息超时，请检查网络或链接"}
    except Exception as e:
        return {"error": str(e)}


def download_video(url, format_id=None, output_template="%(title)s.%(ext)s"):
    """下载视频（在后台线程中执行）"""
    def _download():
        cmd = [
            _YTDLP_PATH,
            "--no-check-formats",  # 避免 n-challenge 导致的格式检查失败
            "--newline",
            "-o", os.path.join(DOWNLOAD_DIR, output_template),
        ]

        # 使用传入的格式 ID，如未指定则用最佳格式
        if format_id and format_id.strip():
            cmd.extend(["-f", format_id])
        else:
            cmd.extend(["-f", "bestvideo+bestaudio/best"])

        cmd.extend(_build_extra_args())
        cmd.append(url)

        print(f"[调试-下载] 执行命令: {' '.join(cmd)}")

        try:
            process = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1
            )
            for line in iter(process.stdout.readline, ""):
                line = line.strip()
                if line:
                    print(f"[yt-dlp] {line}")
            process.wait()
            print(f"[调试-下载] 进程退出码: {process.returncode}")
        except Exception as e:
            print(f"[错误] {e}")

    thread = threading.Thread(target=_download, daemon=True)
    thread.start()
    return thread


# ============================================================
# Flask 路由
# ============================================================
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/info", methods=["POST"])
def api_info():
    """获取视频信息"""
    data = request.get_json()
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"error": "请输入视频链接"})

    # 简单验证 URL 格式
    if not re.match(r"https?://", url):
        return jsonify({"error": "链接格式不正确，请以 http:// 或 https:// 开头"})

    info = get_video_info(url)
    return jsonify(info)


@app.route("/api/download", methods=["POST"])
def api_download():
    """开始下载"""
    data = request.get_json()
    url = data.get("url", "").strip()
    format_id = data.get("format_id", "")

    if not url:
        return jsonify({"error": "请输入视频链接"})

    download_video(url, format_id if format_id else None)
    return jsonify({"message": "下载已开始"})


@app.route("/api/proxy", methods=["GET", "POST"])
def api_proxy():
    """获取或设置代理配置"""
    if request.method == "POST":
        data = request.get_json()
        proxy = data.get("proxy", "").strip()
        global current_proxy
        current_proxy = proxy
        _save_config()  # 持久化保存
        status = "已启用" if proxy else "已关闭"
        print(f"[代理] 代理 {status}: {proxy if proxy else '无'}")
        return jsonify({"proxy": current_proxy, "message": f"代理{status}"})

    # GET 请求 — 返回当前代理配置
    return jsonify({"proxy": current_proxy})


@app.route("/api/cookies", methods=["GET", "POST"])
def api_cookies():
    """获取或设置 cookies 浏览器配置"""
    if request.method == "POST":
        data = request.get_json()
        browser = data.get("browser", "").strip()
        global current_cookies_browser
        current_cookies_browser = browser
        _save_config()  # 持久化保存
        status = f"已启用 ({browser})" if browser else "已关闭"
        print(f"[Cookies] 浏览器 cookies {status}")
        return jsonify({"cookies_browser": current_cookies_browser, "message": f"浏览器 cookies {status}"})

    # GET 请求 — 返回当前 cookies 配置及支持的浏览器列表
    return jsonify({
        "cookies_browser": current_cookies_browser,
        "supported_browsers": SUPPORTED_BROWSERS
    })


# ============================================================
# 入口
# ============================================================
if __name__ == "__main__":
    # 自动打开浏览器
    import webbrowser
    port = 5000
    print(f"🎬 YouTube 下载器已启动！")
    print(f"🌐 打开浏览器访问: http://127.0.0.1:{port}")
    print(f"📁 下载目录: {DOWNLOAD_DIR}")
    print(f"📦 yt-dlp: {_YTDLP_PATH}")
    if current_proxy:
        print(f"🔌 代理: {current_proxy}")
    if current_cookies_browser:
        print(f"🍪 Cookies: {current_cookies_browser}")
    print("=" * 50)
    webbrowser.open(f"http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, debug=False)
