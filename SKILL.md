---
name: mp-draft-push
description: 将现成的文章内容发布到微信公众号草稿箱。当用户说"发布文章"、"发布到草稿箱"、"publish to draft"、"推送到公众号"、"发布到公众号"时触发。
agent_created: true
---

# mp-draft-push

## 功能说明

接收调用方提供的文章内容，上传封面图（可选），并将文章发布到微信公众号草稿箱。

**不负责**：内容采集、AI 写作、图片生成（但可以接收外部生成的封面图路径）。

---

## 核心规则：两阶段确认发布（必须遵守）

**绝对禁止未经用户确认就直接推送到公众号草稿箱。** 必须严格按以下两阶段执行：

### 阶段一：准备（Prepare）— 生成内容 + 本地预览

1. 生成/接收文章 HTML、标题、摘要
2. 接收或生成封面图（如有）
3. 将文章 HTML 和封面图保存到本地临时目录
4. 用 `present_files` 或文件路径展示给用户预览
5. **停止**，向用户确认："文章和封面已生成，请检查预览。确认无误后回复「确认发布」，我将推送到公众号草稿箱。"

### 阶段二：发布（Publish）— 仅在用户明确确认后执行

**触发条件**：用户明确说"确认发布"、"发布"、"推送到草稿箱"、"可以发了"等肯定指令。

1. 读取阶段一保存的 HTML 文件和封面图路径
2. 创建 `publish_config.json`
3. 先用 `--preview` 模式验证内容格式（检查文件存在性、内容大小、HTML 合规性）
4. 验证通过后，执行 `publish.py` 推送到草稿箱
5. 告知用户草稿 ID，提示前往后台检查

**如果用户要求修改**：回到阶段一重新生成，不要推送旧版本。

---

## 所需参数

调用方（用户或其他 Skill）需要提供：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `title` | string | 是 | 文章标题（不超过 64 字节，约 21 个中文字符） |
| `digest` | string | 是 | 文章摘要（显示在分享卡片上） |
| `content_html` | string | 是 | 文章正文 HTML（使用内联样式） |
| `cover_image_path` | string | 否 | 封面图本地路径（如不提供则无封面） |

---

## 配置信息

通过 `.env` 文件配置（位于本 Skill 目录下）：

### 基础配置（必填）

| 变量 | 说明 |
|------|------|
| `WECHAT_APPID` | 微信公众号 AppID |
| `WECHAT_SECRET` | 微信公众号 AppSecret |

### 可选配置

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `WECHAT_AUTHOR` | 文章署名 | `Author` |
| `DEFAULT_COVER_URL` | 无封面图时的兜底 URL | 空 |
| `RELAY_URL` | 中继服务器地址（格式 `http://<服务器IP>:8080`） | 空 |
| `RELAY_KEY` | 中继服务器密钥 | 空 |

> **两种配置方式**：
> - **方式一（直连）**：只配 `WECHAT_APPID` + `WECHAT_SECRET`，需把当前机器 IP 加入微信白名单
> - **方式二（中继）**：额外配 `RELAY_URL` + `RELAY_KEY`，所有请求经云服务器转发，无需每次更新白名单
>
> 详见 `README.md`。

---

## Step 1: 接收参数 + 生成内容 + 本地预览（阶段一）

1. 生成/接收文章 HTML、标题、摘要
2. 接收封面图路径（如有）
3. 将文件保存到本地临时目录
4. 展示给用户预览
5. **停止并等待用户确认**

若调用方没有提供 `cover_image_path`，检查环境变量 `DEFAULT_COVER_URL`：
- 有值：下载到本地临时文件再上传
- 无值：`thumb_media_id` 留空（草稿不含封面，微信可能返回 errcode 40007）

---

## Step 2: 用户确认后发布（阶段二）

**仅在用户明确确认后执行。**

### 预览验证（--preview 模式）

先验证内容格式，不调用微信 API：

```bash
python3 scripts/publish.py /tmp/mp_draft_config.json --preview
```

预览模式会检查：
- 配置文件字段完整性
- 正文 HTML 文件存在性
- 内容大小（微信限制：正文 HTML 不超过 ~20000 字符，中文按 2 字符计算）
- 自动清理 `<a href>` 外部链接标签（微信草稿 API 不支持，会导致 errcode 45166）

### 正式发布

预览通过后执行：

```bash
python3 scripts/publish.py /tmp/mp_draft_config.json
```

### 配置文件格式

```json
{
  "title": "文章标题",
  "digest": "文章摘要",
  "content_html_file": "/path/to/article_body.html",
  "cover_image_path": "/path/to/cover.png",
  "author": "作者名"
}
```

字段说明：
- `content_html_file`：正文 HTML 文件路径（优先）
- `content_html`：也可以直接嵌入 HTML 字符串（二选一）
- `cover_image_path`：封面图本地路径（可选）
- `author`：可选，默认读 `.env` 的 `WECHAT_AUTHOR`

### Bash + curl + jq 兜底方案

如果 Python 不可用但 `jq` 已安装，使用传统 bash 脚本方案：

```bash
source ./scripts.sh

# 1. 获取 token
TOKEN=$(get_wechat_token)

# 2. 上传封面图（返回 media_id）
RESP=$(upload_wechat_image "$TOKEN" "$cover_image_path")
THUMB_ID=$(echo "$RESP" | jq -r '.media_id')

# 3. 构建并发布草稿
jq -n \
  --arg title "$title" \
  --arg author "${WECHAT_AUTHOR:-Author}" \
  --arg digest "$digest" \
  --arg content "$content_html" \
  --arg thumb_media_id "$THUMB_ID" \
  '{articles:[{title:$title,author:$author,digest:$digest,content:$content,thumb_media_id:$thumb_media_id,need_open_comment:1,only_fans_can_comment:0}]}' \
  > /tmp/draft.json

create_draft "$TOKEN" /tmp/draft.json
```

---

## Step 3: 提示用户检查

发布完成后输出：

```
草稿发布成功！

文章信息
- 标题：{title}
- 摘要：{digest}
- 草稿 ID：{DRAFT_MEDIA_ID}

请前往微信公众号后台检查并发布：
https://mp.weixin.qq.com

检查要点：
1. 图片是否正常显示
2. 排版是否正确
3. 标题和摘要是否合适
4. 确认无误后点击"发布"
```

---

## HTML 内联样式参考

```html
<section style="font-family: -apple-system, sans-serif; line-height: 1.8; color: #333; padding: 15px;">
  <p style="margin-bottom: 20px;">段落内容</p>

  <h2 style="border-bottom: 1px solid #eee; padding-bottom: 8px;">标题</h2>

  <p style="text-align: center; margin: 25px 0;">
    <img src="{mmbiz_img_url}" style="max-width: 100%; border-radius: 6px;">
  </p>

  <blockquote style="background: #f6f8fa; border-left: 4px solid #ddd; padding: 12px 16px;">
    引用内容
  </blockquote>
</section>
```

---

## 踩坑记录

1. **Windows 中文乱码**：bash 命令行传中文参数到 Python 脚本会乱码。解决方案：使用 JSON 配置文件传参，Python 用 `utf-8` 读取。
2. **封面图上传**：Python 标准库 `urllib` 构建 multipart/form-data 很繁琐且容易出错。解决方案：直接调用 `curl -F media=@{path}`。
3. **access_token URL 拼写**：`grant_type` 必须是 `client_credential`（注意拼写），写错会返回错误码。
4. **JSON 中文编码**：创建草稿的 JSON payload 必须用 `ensure_ascii=False`，否则中文会变成 `\uXXXX` 转义序列。
5. **完整 HTML 还是 body 片段**：`content_html` 字段只需要正文 `<section>` 片段（不需要 `<html><body>` 包装），否则微信编辑器会显示异常。
6. **`<a href>` 导致 errcode 45166**：微信草稿 API 不支持内容中的 `<a href>` 外部链接标签。`publish.py` 中 `sanitize_content()` 函数自动移除 `<a>` 标签但保留内部文本。
7. **内容大小限制**：微信草稿 API 对正文 HTML 有大小限制（约 20000 字符，中文按 2 字符计算）。超过限制会返回 errcode 45166。解决方案：控制文章长度，长文拆分。

---

## 注意事项

1. **中文编码**：JSON 必须用 `ensure_ascii=False`
2. **标题长度**：最多 64 字节（约 21 个中文字符）
3. **access_token**：有效期 2 小时，每次需重新获取
4. **图片域名**：文章内图片只能使用微信返回的 `mmbiz.qpic.cn` URL
5. **依赖**：Python3（推荐）或 jq + bash + curl（兜底）
6. **两阶段确认**：绝对禁止未经用户确认就推送草稿箱。必须先本地预览，用户确认后再发布。
