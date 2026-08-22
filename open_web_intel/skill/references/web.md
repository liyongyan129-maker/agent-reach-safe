# 网页阅读 / RSS / V2EX

通用网页、RSS 订阅、V2EX 论坛。全部本地处理，内容直接从源头抓取，不经第三方中转。

## 通用网页（本地抓取）

open_web_intel 的 web channel 直接抓取目标 URL 并转成 Markdown，数据不出本机。

```bash
python3 -c "from open_web_intel.channels.web import WebChannel; print(WebChannel().read('URL'))"
```

**适用场景**: 读取任意公开网页正文（博客、文档、新闻、GitHub 页面等）。

> 只接受公开 http(s) URL；内网 IP、localhost、云 metadata 地址等会被拒绝。
> 遇到反爬验证页会报错，此时换站点专用工具或浏览器读取。

## RSS (feedparser)

```python
python3 -c "
import feedparser
for e in feedparser.parse('FEED_URL').entries[:5]:
    print(f'{e.title} — {e.link}')
"
```

**适用场景**: 订阅博客、新闻源等 RSS/Atom feed。

## V2EX (公开 API)

```bash
# 热门主题
curl -s "https://www.v2ex.com/api/topics/hot.json" -H "User-Agent: open-web-intel/1.0"

# 指定节点最新主题
curl -s "https://www.v2ex.com/api/topics/show.json?node_name=python" -H "User-Agent: open-web-intel/1.0"

# 帖子详情 + 回复
curl -s "https://www.v2ex.com/api/topics/show.json?id=123456" -H "User-Agent: open-web-intel/1.0"
curl -s "https://www.v2ex.com/api/replies/show.json?topic_id=123456" -H "User-Agent: open-web-intel/1.0"

# 用户信息
curl -s "https://www.v2ex.com/api/members/show.json?username=alice" -H "User-Agent: open-web-intel/1.0"
```

**适用场景**: 技术话题、社区讨论、节点浏览。V2EX 公开 API 无搜索端点，搜索请直接访问
`https://www.v2ex.com/?q=QUERY`。

## 选择指南

| 场景 | 推荐工具 |
|-----|---------|
| 通用网页 | WebChannel 本地抓取 |
| RSS 订阅 | feedparser |
| V2EX 技术讨论 | V2EX 公开 API |
