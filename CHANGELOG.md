# Changelog

本项目所有重要变更都会记录在此文件。

---

## [1.0.0] - 2026-08-19

首个正式版本。

### 定位

零登录、零 Cookie、零第三方数据服务的 AI Agent 互联网读取层。

### 支持的平台

- 🌐 网页 — 本地抓取（urllib + HTML→Markdown），数据不出本机
- 📺 YouTube — yt-dlp 字幕、视频信息、搜索、评论
- 📦 GitHub — gh CLI（官方工具）
- 📺 B站 — bili-cli 搜索/热门/排行/详情 + 公开搜索 API 兜底
- 💻 V2EX — 公开 API 热门/节点/帖子/用户
- 📡 RSS — feedparser

### 能力

- `install` — 一键安装器，默认只读检查，`--system` 显式授权
- `doctor` — 体检引擎，报告每个渠道的健康状态和当前后端
- `check-update` / `watch` — 版本检查与定时巡检
- `configure` — 可选 GitHub Token / 网络代理配置
- `uninstall` — 清理配置与 skill 文件

### 安全

- 凭据本地存储（`~/.open-web-intel/config.yaml`，权限 600）
- 本地抓取带 SSRF 防护（拒绝内网 IP、localhost、云 metadata 地址）
- 默认安全：安装只读，显式 `--system` 才写系统
- 不支持任何需要登录 Cookie 的平台
