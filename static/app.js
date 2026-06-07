/**
 * YouTube 下载器 - 前端逻辑
 */

// ============================================================
// 状态管理
// ============================================================
let currentInfo = null;     // 当前视频信息
let selectedFormat = null;  // 选中格式的 ID
let isDownloading = false;

// ============================================================
// DOM 元素引用
// ============================================================
const urlInput = document.getElementById("url-input");
const fetchBtn = document.getElementById("fetch-btn");
const loading = document.getElementById("loading");
const error = document.getElementById("error");
const videoInfo = document.getElementById("video-info");
const videoTitle = document.getElementById("video-title");
const videoUploader = document.getElementById("video-uploader");
const videoDuration = document.getElementById("video-duration");
const videoThumbnail = document.getElementById("video-thumbnail");
const formatList = document.getElementById("format-list");
const downloadBtn = document.getElementById("download-btn");
const progressSection = document.getElementById("progress-section");
const progressFill = document.getElementById("progress-fill");
const progressText = document.getElementById("progress-text");

// ============================================================
// 工具函数
// ============================================================
function formatDuration(seconds) {
    if (!seconds) return "";
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    return `${m}:${String(s).padStart(2, "0")}`;
}

function formatFilesize(bytes) {
    if (!bytes) return "大小未知";
    const units = ["B", "KB", "MB", "GB"];
    let i = 0;
    let size = bytes;
    while (size >= 1024 && i < units.length - 1) {
        size /= 1024;
        i++;
    }
    return `${size.toFixed(1)} ${units[i]}`;
}

function showLoading(show) {
    loading.classList.toggle("hidden", !show);
}

function showError(msg) {
    error.textContent = msg;
    error.classList.remove("hidden");
    videoInfo.classList.add("hidden");
}

function hideError() {
    error.classList.add("hidden");
}

// ============================================================
// 核心功能
// ============================================================

/**
 * 获取视频信息
 */
async function fetchInfo() {
    const url = urlInput.value.trim();
    if (!url) {
        showError("请输入 YouTube 视频链接");
        return;
    }

    // 重置状态
    hideError();
    videoInfo.classList.add("hidden");
    progressSection.classList.add("hidden");
    showLoading(true);
    fetchBtn.disabled = true;

    try {
        const response = await fetch("/api/info", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url }),
        });

        const data = await response.json();

        if (data.error) {
            showError(data.error);
            return;
        }

        // 保存信息
        currentInfo = data;
        selectedFormat = null;
        downloadBtn.disabled = true;

        // 渲染视频信息
        renderVideoInfo(data);
        renderFormats(data.formats || []);

        videoInfo.classList.remove("hidden");
    } catch (err) {
        showError("网络错误，请检查后端是否运行");
    } finally {
        showLoading(false);
        fetchBtn.disabled = false;
    }
}

/**
 * 渲染视频信息
 */
function renderVideoInfo(info) {
    videoTitle.textContent = info.title;
    videoUploader.textContent = `👤 ${info.uploader}`;
    videoDuration.textContent = `⏱ ${formatDuration(info.duration)}`;
    videoThumbnail.src = info.thumbnail || "";
}

/**
 * 渲染格式列表
 */
function renderFormats(formats) {
    if (!formats || formats.length === 0) {
        formatList.innerHTML = `<div class="format-option" style="justify-content:center;color:#8888bb">
            没有可用格式信息
        </div>`;
        return;
    }

    // 在最前面插入"最佳画质+最佳音频"选项
    const bestOptionHtml = `
        <label class="format-option best-option" data-format-id="bestvideo+bestaudio">
            <input type="radio" name="format" value="bestvideo+bestaudio" checked />
            <span class="format-label">
                <span class="format-name">
                    <span class="best-badge">⭐ 推荐</span>
                    最佳画质 + 最佳音频
                </span>
                <span class="format-meta">
                    <span class="format-id-badge">auto</span>
                    yt-dlp 自动选择
                </span>
            </span>
        </label>
    `;

    formatList.innerHTML = bestOptionHtml + formats.map((f, index) => {
        const label = buildFormatLabel(f);
        const size = formatFilesize(f.filesize);
        return `
            <label class="format-option" data-format-id="${f.id}">
                <input type="radio" name="format" value="${f.id}" />
                <span class="format-label">
                    <span class="format-name">${label}</span>
                    <span class="format-meta">
                        <span class="format-id-badge">${f.id}</span>
                        ${size}
                    </span>
                </span>
            </label>
        `;
    }).join("");

    // 默认选中"最佳画质+最佳音频"
    selectedFormat = "bestvideo+bestaudio";
    formatList.querySelector(".best-option").classList.add("selected");
    downloadBtn.disabled = false;

    // 监听选中事件
    formatList.querySelectorAll('input[type="radio"]').forEach(radio => {
        radio.addEventListener("change", function () {
            formatList.querySelectorAll(".format-option").forEach(el =>
                el.classList.remove("selected")
            );
            this.closest(".format-option").classList.add("selected");
            selectedFormat = this.value;
            downloadBtn.disabled = false;
        });
    });
}

/**
 * 构建格式显示名称
 */
function buildFormatLabel(f) {
    if (!f.format) return f.id;

    const hasVideo = f.vcodec && f.vcodec !== "none";
    const hasAudio = f.acodec && f.acodec !== "none";

    let label = f.format;
    if (f.resolution) {
        label += ` ${f.resolution}`;
    }

    // 显示编码格式
    const codecStr = getCodecLabel(f.vcodec, f.acodec);
    if (codecStr) {
        label += ` · ${codecStr}`;
    }

    if (hasVideo && !hasAudio) {
        label += " (仅视频)";
    } else if (!hasVideo && hasAudio) {
        label += " (仅音频)";
    }
    label += ` .${f.ext}`;
    return label;
}

/**
 * 提取友好的编码名称
 */
function getCodecLabel(vcodec, acodec) {
    if (!vcodec || vcodec === "none") {
        // 纯音频
        if (!acodec || acodec === "none") return "";
        return acodecLabel(acodec);
    }
    // 视频编码
    const v = videoCodecLabel(vcodec);
    if (!acodec || acodec === "none") return v;
    return `${v} / ${acodecLabel(acodec)}`;
}

function videoCodecLabel(codec) {
    if (!codec || codec === "none") return "";
    const c = codec.toLowerCase();
    if (c.includes("av01")) return "AV1";
    if (c.includes("vp9")) return "VP9";
    if (c.includes("vp8")) return "VP8";
    if (c.includes("avc1") || c.includes("h264") || c.includes("h.264")) return "H.264";
    if (c.includes("h265") || c.includes("hevc") || c.includes("h.265")) return "H.265";
    // 取简短形式
    return codec.split(".")[0] || codec;
}

function acodecLabel(codec) {
    if (!codec || codec === "none") return "";
    const c = codec.toLowerCase();
    if (c.includes("opus")) return "Opus";
    if (c.includes("mp4a")) return "AAC";
    if (c.includes("aac")) return "AAC";
    if (c.includes("mp3")) return "MP3";
    if (c.includes("vorbis")) return "Vorbis";
    return codec.split(".")[0] || codec;
}

/**
 * 开始下载
 */
async function startDownload() {
    const url = urlInput.value.trim();
    if (!url || !selectedFormat || isDownloading) return;

    isDownloading = true;
    downloadBtn.disabled = true;
    fetchBtn.disabled = true;
    progressSection.classList.remove("hidden");
    progressFill.style.width = "0%";
    progressText.textContent = "正在开始下载...";

    try {
        const response = await fetch("/api/download", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                url,
                format_id: selectedFormat,
            }),
        });

        const data = await response.json();

        if (data.error) {
            progressText.textContent = `❌ ${data.error}`;
            return;
        }

        // 下载已开始（目前是后台异步，简单提示）
        progressFill.style.width = "100%";
        progressText.textContent = "✅ 下载任务已提交！请查看下载目录";
    } catch (err) {
        progressText.textContent = "❌ 下载请求失败";
    } finally {
        isDownloading = false;
        downloadBtn.disabled = false;
        fetchBtn.disabled = false;
    }
}

// ============================================================
// 键盘事件
// ============================================================
urlInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
        fetchInfo();
    }
});

// ============================================================
// 代理配置
// ============================================================

/**
 * 保存代理配置
 */
async function saveProxy() {
    const input = document.getElementById("proxy-input");
    const proxy = input.value.trim();
    const btn = document.querySelector("#proxy-section .btn-save");
    btn.disabled = true;
    btn.textContent = "保存中...";

    try {
        const response = await fetch("/api/proxy", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ proxy }),
        });
        const data = await response.json();
        updateProxyStatus(data.proxy);
    } catch (err) {
        alert("保存代理配置失败");
    } finally {
        btn.disabled = false;
        btn.textContent = "保存";
    }
}

/**
 * 关闭代理
 */
async function clearProxy() {
    const btn = document.querySelector("#proxy-section .btn-clear");
    btn.disabled = true;

    try {
        const response = await fetch("/api/proxy", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ proxy: "" }),
        });
        const data = await response.json();
        document.getElementById("proxy-input").value = "";
        updateProxyStatus(data.proxy);
    } catch (err) {
        alert("关闭代理失败");
    } finally {
        btn.disabled = false;
    }
}

/**
 * 更新界面上的代理状态显示
 */
function updateProxyStatus(proxy) {
    const indicator = document.getElementById("proxy-status-indicator");
    if (proxy) {
        indicator.textContent = `已启用`;
        indicator.className = "config-status proxy-on";
    } else {
        indicator.textContent = "未配置";
        indicator.className = "config-status";
    }
}

/**
 * 页面加载时获取当前代理配置
 */
async function loadProxyConfig() {
    try {
        const response = await fetch("/api/proxy");
        const data = await response.json();
        if (data.proxy) {
            document.getElementById("proxy-input").value = data.proxy;
        }
        updateProxyStatus(data.proxy);
    } catch (err) {
        console.error("获取代理配置失败", err);
    }
}

// 页面加载完成后获取代理配置
document.addEventListener("DOMContentLoaded", loadProxyConfig);

// ============================================================
// Cookies 配置
// ============================================================

/**
 * 保存 Cookies 浏览器配置
 */
async function saveCookies() {
    const select = document.getElementById("cookies-browser-select");
    const browser = select.value;
    if (!browser) {
        alert("请先选择一个浏览器");
        return;
    }
    const btn = document.querySelector("#cookies-section .btn-save");
    btn.disabled = true;
    btn.textContent = "启用中...";

    try {
        const response = await fetch("/api/cookies", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ browser }),
        });
        const data = await response.json();
        updateCookiesStatus(data.cookies_browser);
    } catch (err) {
        alert("启用 cookies 失败");
    } finally {
        btn.disabled = false;
        btn.textContent = "启用";
    }
}

/**
 * 关闭 Cookies
 */
async function clearCookies() {
    const btn = document.querySelector("#cookies-section .btn-clear");
    btn.disabled = true;

    try {
        const response = await fetch("/api/cookies", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ browser: "" }),
        });
        const data = await response.json();
        document.getElementById("cookies-browser-select").value = "";
        updateCookiesStatus(data.cookies_browser);
    } catch (err) {
        alert("关闭 cookies 失败");
    } finally {
        btn.disabled = false;
    }
}

/**
 * 更新界面上的 cookies 状态显示
 */
function updateCookiesStatus(browser) {
    const indicator = document.getElementById("cookies-status-indicator");
    if (browser) {
        indicator.textContent = `${browser}`;
        indicator.className = "config-status proxy-on";
    } else {
        indicator.textContent = "未配置";
        indicator.className = "config-status";
    }
}

/**
 * 页面加载时获取当前 cookies 配置并填充浏览器列表
 */
async function loadCookiesConfig() {
    try {
        const response = await fetch("/api/cookies");
        const data = await response.json();

        // 填充浏览器下拉框
        const select = document.getElementById("cookies-browser-select");
        select.innerHTML = '<option value="">-- 选择浏览器 --</option>';
        (data.supported_browsers || []).forEach(browser => {
            const option = document.createElement("option");
            option.value = browser;
            option.textContent = browser.charAt(0).toUpperCase() + browser.slice(1);
            select.appendChild(option);
        });

        if (data.cookies_browser) {
            select.value = data.cookies_browser;
        }
        updateCookiesStatus(data.cookies_browser);
    } catch (err) {
        console.error("获取 cookies 配置失败", err);
    }
}

// 页面加载完成后获取 cookies 配置
document.addEventListener("DOMContentLoaded", loadCookiesConfig);
