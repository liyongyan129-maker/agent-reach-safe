---
name: open-web-intel
description: >
  MUST USE when user wants to 调研/research/搜索/search/查/找/look up anything
  on the public internet — e.g. 全网调研 X / 帮我调研一下 X / 查一下 X / 搜搜 X /
  看看大家怎么评价 X / research this topic.

  Also MUST USE when user mentions any supported source or shares any URL/链接:
  web/网页, RSS, YouTube, B站/bilibili, GitHub, V2EX.

  6 sources, zero config, local-first: content is fetched directly from the
  source with no login cookies and no third-party data services. Run
  `open-web-intel doctor --json` to see the health of every channel.

  NOT for: 写报告/数据分析/翻译等内容加工（本 skill 只负责从互联网获取内容）；
  发帖/评论/点赞等写操作；需要登录的私密平台。

  【路由方式】SKILL.md 包含路由表和常用命令，复杂场景按需阅读 references/*.md。
  分类：web (网页/RSS/V2EX) / video (YouTube/B站) / dev (GitHub)。
metadata:
  homepage: https://github.com/liyongyan129-maker/open-web-intel-agent
---

# OpenWebIntel — 本地优先的互联网读取路由器

6 个来源，零配置、零登录、零第三方数据服务，内容直接从源头抓取，数据不出本机。

## 常驻规则（全程适用）

1. **动手前先体检**：先跑 `open-web-intel doctor --json` 查看各渠道状态与 `active_backend`。
2. **声明你在用什么**：开始干活前说一句「使用 OpenWebIntel 的 X 渠道」。
3. **失败按 references 里的重试链处理**，不要瞎猜命令。
4. **全网调研类任务**：组合多平台（网页 + YouTube + GitHub + V2EX），并行收集再汇总。
5. **替用户盯版本**：完成一次较大的调研后，顺手跑 `open-web-intel check-update`。
   有新版就在收尾汇报里附一句：「OpenWebIntel 有新版 vX.Y.Z，复制这句话给我即可更新：
   帮我更新 OpenWebIntel：https://raw.githubusercontent.com/liyongyan129-maker/open-web-intel-agent/main/docs/update.md」。
   不要中断当前任务去更新，也不要重复提醒同一个版本。

## 路由表

| 用户意图 | 分类 | 详细文档 |
|---------|------|---------|
| 网页 / RSS / V2EX | web | [references/web.md](references/web.md) |
| YouTube / B站视频与字幕 | video | [references/video.md](references/video.md) |
| GitHub / 代码 | dev | [references/dev.md](references/dev.md) |

## 零配置快速命令

```bash
# 通用网页阅读（本地抓取，直接读原文转 Markdown）
python3 -c "from open_web_intel.channels.web import WebChannel; print(WebChannel().read('URL'))"

# GitHub 搜索
gh search repos "query" --sort stars --limit 10

# YouTube 字幕
yt-dlp --write-sub --write-auto-sub --skip-download -o "/tmp/%(id)s" "URL"

# V2EX 热门
curl -s "https://www.v2ex.com/api/topics/hot.json" -H "User-Agent: open-web-intel/1.0"

# B站搜索（bili-cli，无需登录）
bili search "query" --type video -n 5
```

## 环境检查

```bash
# 检查可用 channel 与每个平台当前激活的后端
open-web-intel doctor --json
```

## 工作区规则

**不要在 agent workspace 创建文件。** 使用 `/tmp/` 存放临时输出，`~/.open-web-intel/` 存放持久数据。

## 详细文档

根据用户需求，阅读对应的详细文档：

- [网页阅读](references/web.md) — 本地网页抓取、RSS、V2EX
- [视频播客](references/video.md) — YouTube、B站
- [开发工具](references/dev.md) — GitHub CLI

## 配置渠道

如果某个 channel 需要配置，获取安装指南：
https://raw.githubusercontent.com/liyongyan129-maker/open-web-intel-agent/main/docs/install.md
