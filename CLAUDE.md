# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

这是一个面向 **x.ai / Grok 公开 Web 认证链路** 的协议研究客户端，用纯 HTTP 复现 `注册 → SSO → OAuth PKCE → 导出本地 auth JSON` 整条链路。

## Project Structure

```
.
├── run.py                         # 主入口：注册 + SSO + OAuth + 导出
├── xai_oauth_login.py             # 单独 OAuth 登录
├── xai_oauth_export_cliproxyapi.py # 导出为 CLIProxyAPI 兼容格式
├── xai_build_quota_probe.py       # 探测 Build 用量信号
├── xconsole_client/               # 协议库（Python 包）
│   ├── client.py                  # 注册流程
│   ├── sso.py                     # SSO 处理
│   ├── oauth_protocol.py          # 纯协议 OAuth
│   ├── xai_oauth.py               # PKCE / 导出 / 回退
│   ├── solver.py                  # Turnstile 解算
│   ├── fingerprint.py             # TLS/HTTP 指纹
│   ├── grpcweb.py                 # gRPC-web 邮箱验证码
│   ├── mailbox.py                 # 邮箱处理
│   ├── tempmail_transport.py      # 临时邮箱传输
│   └── config.py                  # 配置
├── alias_mail/                    # 可选：Cloudflare 邮箱助手
└── cliproxyapi_auth/              # 导出的 auth 文件（运行时生成）
```

运行时产物（gitignore）：`sso_output/`, `oauth_output/`, `accounts_output/`, `cliproxyapi_auth/`

## Architecture

```
run.py --> client.py (注册) --> sso.py (SSO) --> oauth_protocol.py (OAuth PKCE) --> 导出 auth JSON
```

SSO 不能单独生成 CPA auth 文件；必须完成 OAuth 拿到 `access_token` / `refresh_token` 后才能导出。

## Development Setup

```bash
# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # 或 .venv\Scripts\activate (Windows)
pip install -r requirements.txt
cp .env.example .env
# 编辑 .env 填入你的 API keys
```

## Common Commands

```bash
# 完整链路：注册 + SSO + OAuth + 导出
python run.py -n 1

# 并发注册（OAuth 仍串行）
python run.py -n 5 -t 3

# 自建 Cloudflare 邮箱后端
python run.py -n 1 -e cloudflare

# 仅注册 + SSO（不导出 CPA auth）
python run.py -n 1 --no-oauth

# 协议 OAuth 调试日志
python run.py -n 1 --oauth-debug

# 指定 CLIProxyAPI auth 目录
python run.py -n 1 --cliproxyapi-auth-dir /path/to/CLIProxyAPI/data/auth

# 已有账号单独走 OAuth
python xai_oauth_login.py

# 导出 oauth_output 记录为 CPA auth
python xai_oauth_export_cliproxyapi.py --cliproxyapi-auth-dir ./cliproxyapi_auth

# 语法检查
python -m compileall run.py xconsole_client alias_mail
```

## Environment Variables

| 变量 | 必须 | 说明 |
|---|---|---|
| `YESCAPTCHA_API_KEY` | 是 | Turnstile 打码 |
| `TEMPMAIL_API_KEY` | `-e tempmail` 时 | 临时邮箱 |
| `CLOUDFLARE_API_TOKEN` | `-e cloudflare` 时 | CF API token |
| `CLOUDFLARE_ACCOUNT_ID` | 同上 | CF 账户 ID |
| `CLOUDFLARE_D1_DB_ID` | 同上 | D1 数据库 ID |
| `ALIAS_MAIL_DOMAINS` | 同上 | 控制域名（逗号分隔） |
| `CLIPROXYAPI_AUTH_DIR` | 否 | 默认 `./cliproxyapi_auth` |
| `HTTPS_PROXY` / `HTTP_PROXY` | 否 | 代理 |

## Coding Style

- **缩进**：4 空格
- **命名**：`snake_case` 函数/变量，`PascalCase` 类，`UPPER_CASE` 常量
- **类型提示**：新增公开函数需添加类型提示
- **异常处理**：保持网络协议阶段明确，保留响应/错误上下文；除非有明确的回退，否则避免宽泛的异常捕获
- **导入组织**：按标准库、第三方、本地顺序分组

## Testing Guidelines

- 协议变更时，验证受影响的最窄流程
- 记录具体命令、脱敏响应状态、预期结果
- 禁止在 fixtures 或日志中包含真实 token、cookie、邮箱、验证码凭据
- 如添加测试，放在 `tests/` 目录，命名如 `test_oauth_protocol.py`
- 优先使用 mock HTTP 响应而非真实第三方调用

## Commit & PR Guidelines

- 使用 Conventional Commit 前缀（如 `docs:`, `fix:`, `refactor:`）
- PR 应说明影响的协议阶段、复现和验证步骤
- 上游 API 变更时，附加脱敏的请求/响应对比
- 敏感凭据暴露通过私密渠道报告（见 SECURITY.md）

## Key Constraints

- **无自动化测试套件**
- **无 formatter 或 linter 配置**
- 依赖第三方公开接口，随时可能因部署变更而失效
- SSO alone ≠ CPA auth；必须完成 OAuth
- Playwright 为可选依赖，默认协议路径不需要