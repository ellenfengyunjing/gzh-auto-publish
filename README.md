# mp-draft-push

> WorkBuddy / AI Agent 技能：将文章内容自动发布到微信公众号草稿箱。支持封面图上传、两阶段确认发布、云服务器中继转发。

---

## 这个 Skill 能做什么

- 接收文章标题、摘要、正文 HTML，自动发布到你的微信公众号草稿箱
- 自动上传封面图到微信素材库
- 支持通过云服务器中继转发，解决 IP 白名单频繁变更的问题
- 内置内容格式校验（`--preview` 模式），发布前自动检查
- 自动清理微信不支持的 HTML 标签（如 `<a href>` 外部链接）

**不负责**：内容采集、AI 写作、图片生成。你可以用其他工具/Skill 生成内容，然后用这个 Skill 发布。

---

## 目录结构

```
mp-draft-push/
├── SKILL.md                              # 技能定义（AI Agent 读取）
├── .env.example                          # 配置模板
├── .gitignore
├── README.md                             # 你正在看的这个文件
├── scripts.sh                            # Bash 辅助脚本（curl + jq 方案）
├── scripts/
│   ├── publish.py                        # Python 发布脚本（推荐）
│   └── publish_with_cover.mjs           # Node.js 发布脚本（带 AI 封面生成）
├── relay/
│   └── relay_server.py                   # 云服务器中继代码（方式二需要）
└── examples/
    ├── publish_config.example.json       # 发布配置示例
    └── article_template.html             # HTML 排版模板
```

---

## 前置条件

### 1. 微信公众号

- 你需要一个**已认证的微信公众号**（订阅号或服务号）
- 需要在后台获取 **AppID** 和 **AppSecret**
- 需要管理员手机（扫码确认 IP 白名单等操作）

**获取 AppID / AppSecret**：

1. 登录 [微信公众平台](https://mp.weixin.qq.com)
2. 左侧菜单：**设置与开发** → **基本配置**
3. 找到「开发者ID(AppID)」和「开发者密码(AppSecret)」
4. 如果 AppSecret 没显示，点击「重置」获取（需要管理员扫码）

### 2. 安装环境

- **Python 3.8+**（推荐，Windows/Mac/Linux 均可）
- 或 **Node.js 18+**（如果使用 .mjs 脚本）
- 或 **bash + curl + jq**（兜底方案）

---

## 安装

### WorkBuddy

将整个文件夹复制到 WorkBuddy 的技能目录：

```bash
# 用户级（所有项目可用，推荐）
cp -r mp-draft-push ~/.workbuddy/skills/

# 项目级（仅当前项目）
cp -r mp-draft-push /your/project/.workbuddy/skills/
```

### 其他 AI Agent（Codex / Claude Code 等）

| AI 工具 | 技能路径 |
|---------|---------|
| Codex | `~/.codex/skills/mp-draft-push/` |
| Claude Code | `~/.claude/skills/mp-draft-push/` |
| 其他 | 参考 respective 文档的 skills 目录 |

---

## 配置

复制配置模板：

```bash
cd ~/.workbuddy/skills/mp-draft-push   # 进入技能目录
cp .env.example .env
```

然后根据你选择的配置方式，编辑 `.env` 文件。

### 两种配置方式

---

### 方式一：IP 白名单直连（简单，适合固定 IP）

**适用场景**：你的电脑/服务器有固定公网 IP，或你能接受每次 IP 变了就手动更新白名单。

#### 第 1 步：配置 .env

编辑 `.env` 文件，只填这两行：

```env
WECHAT_APPID=你的AppID
WECHAT_SECRET=你的AppSecret
```

其他行保持注释或不填。

#### 第 2 步：获取你的公网 IP

打开浏览器，访问 https://cip.pro ，页面上显示的就是你的公网 IP。

#### 第 3 步：添加 IP 白名单

1. 登录 [微信公众平台](https://mp.weixin.qq.com)
2. 左侧菜单：**设置与开发** → **基本配置**
3. 找到「IP 白名单」→ 点击「修改」
4. 填入你的公网 IP
5. **管理员手机扫码确认**，保存

#### 第 4 步：验证

在终端运行：

```bash
cd ~/.workbuddy/skills/mp-draft-push
python3 scripts/publish.py examples/publish_config.example.json --preview
```

如果显示 `Preview validation all passed!`，说明配置正确。

> **注意**：如果你的 IP 经常变化（比如家用宽带、移动办公），每次 IP 变了都要重复第 2-3 步。这时建议用**方式二**。

---

### 方式二：云服务器中继（推荐，一劳永逸）

**适用场景**：你的 IP 经常变化，或者你想从多个地方发布文章，不想每次都改白名单。

**原理**：在一台固定 IP 的云服务器上部署一个小程序，所有微信 API 请求先发给它，由它（固定 IP）转发给微信。只需把云服务器 IP 加入白名单一次，永久生效。

```
你的电脑 ──HTTP──▶ 云服务器(固定IP) ──HTTPS──▶ 微信API
                      │
                      └── IP 已在白名单中
```

#### 第 1 步：准备云服务器

- 一台有固定公网 IP 的云服务器（腾讯云轻量服务器最低配即可，约 ¥50/月）
- 能用 SSH 登录（root 用户或 sudo 用户）
- 服务器上有 Python 3.8+

#### 第 2 步：上传中继代码到服务器

```bash
# 在你的本地电脑执行
scp relay/relay_server.py root@你的服务器IP:/opt/wx-relay/relay_server.py

# 如果目录不存在，先创建：
ssh root@你的服务器IP "mkdir -p /opt/wx-relay"
```

#### 第 3 步：安装依赖

```bash
ssh root@你的服务器IP "pip3 install flask requests"
```

如果提示 pip3 不存在：

```bash
# CentOS / OpenCloudOS
ssh root@你的服务器IP "yum install -y python3-pip"

# Ubuntu / Debian
ssh root@你的服务器IP "apt install -y python3-pip"
```

#### 第 4 步：生成密钥

```bash
ssh root@你的服务器IP "python3 -c 'import secrets; print(secrets.token_hex(16))'"
```

记下输出的那串字符（32 位十六进制），这是你的中继密钥（RELAY_KEY）。

#### 第 5 步：创建系统服务（让中继开机自启、崩溃自动重启）

```bash
ssh root@你的服务器IP 'cat > /etc/systemd/system/wx-relay.service << "EOF"
[Unit]
Description=WeChat API Relay Server
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/wx-relay
Environment=RELAY_SECRET=你刚才生成的密钥
Environment=PORT=8080
ExecStart=/usr/bin/python3 /opt/wx-relay/relay_server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload && systemctl enable wx-relay && systemctl start wx-relay'
```

> 把 `你刚才生成的密钥` 替换成第 4 步拿到的密钥。

#### 第 6 步：验证服务运行

```bash
# 在服务器上测试
ssh root@你的服务器IP "curl -s http://localhost:8080/health"
# 应返回: {"status":"ok"}

# 从你的电脑测试外部访问
curl -s http://你的服务器IP:8080/health
# 应返回: {"status":"ok"}
```

如果外部访问超时，需要去**云服务商控制台**开放端口：

- **腾讯云**：云服务器 → 安全组 → 添加入站规则 → TCP:8080 → 允许
- **阿里云**：云服务器 → 安全组 → 配置规则 → 入方向 → TCP:8080 → 允许
- **AWS**：EC2 → Security Groups → Inbound Rules → TCP:8080 → 0.0.0.0/0

同时检查服务器本地防火墙：

```bash
ssh root@你的服务器IP "firewall-cmd --permanent --add-port=8080/tcp && firewall-cmd --reload"
# 或 ufw:
# ssh root@你的服务器IP "ufw allow 8080/tcp"
```

#### 第 7 步：添加云服务器 IP 到微信白名单

1. 登录 [微信公众平台](https://mp.weixin.qq.com)
2. 左侧菜单：**设置与开发** → **基本配置**
3. 找到「IP 白名单」→ 点击「修改」
4. 填入你的**云服务器的公网 IP**（不是你本地电脑的 IP）
5. **管理员手机扫码确认**，保存

#### 第 8 步：配置本地 .env

编辑技能目录下的 `.env` 文件：

```env
WECHAT_APPID=你的AppID
WECHAT_SECRET=你的AppSecret

# 中继服务器配置
RELAY_URL=http://你的服务器IP:8080
RELAY_KEY=你刚才生成的密钥
```

#### 第 9 步：端到端验证

```bash
curl -s -H "X-Relay-Key: 你的密钥" \
  "http://你的服务器IP:8080/cgi-bin/token?grant_type=client_credential&appid=你的AppID&secret=你的AppSecret"
```

如果返回的内容里有 `access_token`，说明全部配置成功！

如果返回 `errcode: 40164`，说明服务器 IP 还没加白名单，回到第 7 步检查。

---

## 使用方法

### 在 WorkBuddy 中使用（推荐）

直接在对话中触发：

```
帮我发布一篇文章到公众号草稿箱：
- 标题：我的第一篇自动发布文章
- 摘要：这是一篇测试文章
- 正文 HTML：已保存在 /path/to/article.html
- 封面图：/path/to/cover.png
```

或简单说：

```
发布文章到草稿箱
```

WorkBuddy 会引导你提供所需信息，生成预览，确认后发布。

### 直接运行脚本

#### Python（推荐）

创建配置文件 `config.json`：

```json
{
  "title": "我的文章标题",
  "digest": "文章摘要",
  "content_html_file": "/path/to/article.html",
  "cover_image_path": "/path/to/cover.png",
  "author": "作者名"
}
```

先预览验证：

```bash
python3 scripts/publish.py config.json --preview
```

确认无误后发布：

```bash
python3 scripts/publish.py config.json
```

#### Node.js

```bash
node scripts/publish_with_cover.mjs config.json
```

#### Bash（兜底）

```bash
source ./scripts.sh

TOKEN=$(get_wechat_token)
RESP=$(upload_wechat_image "$TOKEN" "/path/to/cover.png")
THUMB_ID=$(echo "$RESP" | jq -r '.media_id')

jq -n \
  --arg title "文章标题" \
  --arg author "${WECHAT_AUTHOR:-Author}" \
  --arg digest "文章摘要" \
  --arg content "<p style='color:#333'>正文内容</p>" \
  --arg thumb_media_id "$THUMB_ID" \
  '{articles:[{title:$title,author:$author,digest:$digest,content:$content,thumb_media_id:$thumb_media_id,need_open_comment:1,only_fans_can_comment:0}]}' \
  > /tmp/draft.json

create_draft "$TOKEN" /tmp/draft.json
```

---

## 发布配置字段说明

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `title` | string | 是 | 文章标题（最多 64 字节，约 21 个中文字符） |
| `digest` | string | 是 | 文章摘要（显示在分享卡片上） |
| `content_html_file` | string | 二选一 | 正文 HTML 文件路径（优先） |
| `content_html` | string | 二选一 | 正文 HTML 字符串 |
| `cover_image_path` | string | 否 | 封面图本地路径 |
| `author` | string | 否 | 作者名，默认读 `.env` 的 `WECHAT_AUTHOR` |

---

## HTML 排版注意事项

1. **所有样式必须内联**：用 `style="..."`，不要用 `<style>` 标签（微信会过滤）
2. **只需正文片段**：用 `<section>` 包裹，不要包含 `<html>` `<head>` `<body>` 标签
3. **图片域名限制**：文章内图片只能用 `mmbiz.qpic.cn` 域名（需先通过微信素材上传接口获取）
4. **不支持外部链接**：`<a href="...">` 标签会被自动移除（保留文字内容），微信草稿 API 不支持
5. **内容大小限制**：正文 HTML 约 20000 字符（中文按 2 字符计算），超长会报错

参考 `examples/article_template.html` 获取排版模板。

---

## 故障排查

| 错误码 | 含义 | 解决方案 |
|--------|------|----------|
| `40164` | IP 不在白名单 | 方式一：把当前 IP 加白名单；方式二：检查中继服务器 IP 是否在白名单 |
| `40001` | AppSecret 错误 | 检查 `.env` 中的 `WECHAT_SECRET` 是否正确 |
| `40007` | media_id 无效 | 封面图上传失败或未提供封面图，检查封面图路径 |
| `45166` | 内容格式错误 | 正文 HTML 有问题：可能含 `<a href>` 标签、内容超长、或含 `<html>/<body>` 标签 |
| `41005` | media data missing | 中继服务器转发文件上传时 header 处理有误，检查 `relay_server.py` 是否为最新版 |
| `403` | 中继鉴权失败 | `.env` 中的 `RELAY_KEY` 与服务器上的 `RELAY_SECRET` 不一致 |

### 中继服务器运维命令

```bash
# 查看服务状态
ssh root@你的服务器IP "systemctl status wx-relay"

# 重启服务
ssh root@你的服务器IP "systemctl restart wx-relay"

# 查看实时日志
ssh root@你的服务器IP "journalctl -u wx-relay -f"

# 更新中继代码后重新部署
scp relay/relay_server.py root@你的服务器IP:/opt/wx-relay/relay_server.py
ssh root@你的服务器IP "systemctl restart wx-relay"
```

---

## 依赖

| 方案 | 依赖 |
|------|------|
| Python（推荐） | Python 3.8+、curl（上传图片用） |
| Node.js | Node.js 18+ |
| Bash（兜底） | bash、curl、jq |

安装 jq：

```bash
# macOS
brew install jq

# Ubuntu / Debian
apt install jq

# CentOS
yum install jq
```

---

## 安全提示

- `.env` 文件包含敏感信息（AppSecret、中继密钥），**不要提交到 Git**（已在 `.gitignore` 中排除）
- 中继服务器默认走 HTTP 明文传输，建议配合 Nginx + HTTPS 使用
- 中继服务器只转发到 `api.weixin.qq.com`，不会被滥用为开放代理
- 中继服务器有密钥鉴权（`X-Relay-Key` 头），没有密钥的请求会被拒绝

---

## License

MIT
