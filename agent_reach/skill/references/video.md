# 视频

YouTube 与 B站的字幕、视频信息、搜索。全程无需登录。

## YouTube (yt-dlp)

### 获取视频元数据

```bash
yt-dlp --dump-json "URL"
```

### 下载字幕

```bash
# 下载字幕（不下载视频）
yt-dlp --write-sub --write-auto-sub --sub-lang "zh-Hans,zh,en" --skip-download -o "/tmp/%(id)s" "URL"

# 然后读取 .vtt 文件
cat /tmp/VIDEO_ID.*.vtt
```

### 获取评论

```bash
# 提取评论（best-effort，不保证完整）
yt-dlp --write-comments --skip-download --write-info-json \
  --extractor-args "youtube:max_comments=20" \
  -o "/tmp/%(id)s" "URL"
# 评论在 .info.json 的 comments 字段中
```

### 搜索视频

```bash
yt-dlp --dump-json "ytsearch5:query"
```

> **字幕注意**: 手动上传的字幕提取可靠；自动生成字幕可能存在行间重复，需后处理。
> **评论注意**: `--write-comments` 基于网页抓取（非 YouTube Data API），部分评论可能丢失。
> 成功标准是实际得到非空字幕内容，不是命令退出码或 `doctor` 的版本探测结果。

## B站 / Bilibili（bili-cli）

> ⚠️ **不要用 yt-dlp 读 B站**：B站风控会 412 拦截 yt-dlp。yt-dlp 只用于 YouTube。

### 视频详情 / 搜索 / 热门 / 排行（bili-cli，只读无需登录）

```bash
# 视频详情（标题/UP主/时长/播放互动数据）
bili video BVxxx

# 搜索视频
bili search "query" --type video -n 5

# 热门视频 / 排行榜
bili hot -n 10
bili rank -n 10
```

### 零配置兜底：搜索 API 直连

```bash
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
curl -s -c /tmp/bili_ck.txt -o /dev/null -A "$UA" "https://www.bilibili.com/"
curl -s -b /tmp/bili_ck.txt -A "$UA" -e "https://www.bilibili.com/" \
  "https://api.bilibili.com/x/web-interface/search/all/v2?keyword=QUERY&page=1"
```

> **安装 bili-cli**: `pipx install bilibili-cli`（只读场景无需登录）。

## 选择指南

| 场景 | 推荐工具 |
|-----|---------|
| YouTube 字幕/信息 | yt-dlp |
| B站视频详情/搜索/热门 | bili-cli |
| B站搜索兜底 | 搜索 API 直连 |
