# AFrame-8K-VR-Player

🚀 **Ultra-HD WebVR Deployment (8K/4K)**

本项目提供了一套完整的 Web 虚拟现实 (VR) 部署方案，专门针对 **8K/4K 全景视频** 进行优化。

---

### 🌟 解决的核心痛点

*   **卡顿问题**：通过 HLS 切片技术，解决超大 8K 视频无法在线流畅播放的问题。
*   **渲染报错**：解决 A-Frame 中常见的 `texImage2D: no video` 和 WebGL 跨域纹理报错。
*   **路径陷阱**：提供了针对 Docker/Nginx 环境的路径叠加修正配置。

---

### 🛠️ 部署流程

1.  **切片**：使用 `hls.exe` (或 FFmpeg 脚本) 将视频转为 `.m3u8` 格式。
2.  **配置**：将仓库中 `nginx/aframe.conf` 复制到你的服务器配置中。
3.  **上线**：
    *   修改 `index.html` 中的 `VIDEO_SOURCES` 资源路径。
    *   启动 Nginx 并访问域名。

---

### 📂 目录结构说明

*   `/src` : 包含优化后的 A-Frame 前端代码。
*   `/nginx` : 针对 HLS 流媒体优化的 Nginx 配置文件。
*   `/scripts` : 视频转码与切片的参考脚本。

---

### 🔗 Live Demo
[点击访问我的 VR 体验馆](https://aframe.valiguan.de)
