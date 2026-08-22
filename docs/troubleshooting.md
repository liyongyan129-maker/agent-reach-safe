# 常见问题排查

## YouTube: yt-dlp 提示缺少 JS runtime

**症状：** `open-web-intel doctor` 显示 YouTube ⚠️，提示「缺少 JS runtime」。

**原因：** yt-dlp 读取 YouTube 需要外部 JS runtime（Node.js 或 Deno）。

**解决：**

```bash
# 安装 Node.js（或 deno）
brew install node        # macOS
apt install nodejs npm   # Debian/Ubuntu

# 然后配置 yt-dlp 使用 Node.js
open-web-intel install --env=auto --system
```

## V2EX: API 连接失败

**症状：** doctor 显示 V2EX ⚠️，报「连接失败」。

**原因：** 某些网络环境下访问 v2ex.com 需要代理。

**解决：**

```bash
open-web-intel configure proxy          # 保存代理
export HTTP_PROXY="http://host:port"
export HTTPS_PROXY="http://host:port"
```

## GitHub: gh CLI 未认证

**症状：** doctor 显示 GitHub ⚠️，提示「未检测到显式认证配置」。

**解决：**

```bash
gh auth login
# 或配置一个只读 token（提升限额到 5000 次/小时）
open-web-intel configure github-token
```

公开仓库读取无需认证；认证只是提升 API 限额和解锁私有仓库。

## B站: bili 命令无法执行

**症状：** doctor 显示 B站 ❌，提示「无法执行」。

**解决：**

```bash
uv tool install --force bilibili-cli
# 或
pipx reinstall bilibili-cli
```

B站搜索不依赖 bili-cli（走公开搜索 API），但热门/排行/视频详情需要它。
