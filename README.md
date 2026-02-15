# AFrame-8K-VR-Player
🚀 Ultra-HD WebVR Deployment (8K/4K)
本项目提供了一套完整的 Web 虚拟现实（VR）部署方案，专门针对 8K 全景视频进行优化。
🌟 解决的核心痛点
卡顿问题：通过 HLS 切片技术，解决超大 8K 视频无法在线流畅播放的问题。
渲染报错：解决 A-Frame 中常见的 texImage2D: no video 和 WebGL 跨域纹理报错。
路径陷阱：提供了针对 Docker/Nginx 环境的路径叠加修正配置。
🛠️ 部署流程
切片：使用 hls.exe 将视频转为 .m3u8。
配置：将 nginx/aframe.conf 复制到你的服务器。
上线：修改 index.html 中的资源路径，启动访问.
