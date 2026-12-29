# Fal CLI 安装与使用指南

> fal.ai 官方 CLI（随 Python SDK 一起发布），用于调用 fal 模型、管理队列、部署应用和管理密钥。官方文档：https://fal.ai/docs/api-reference/python-sdk/cli

## 安装

推荐用 `uv tool` 隔离安装（不污染任何项目 venv）：

```bash
uv tool install fal
```

> **网络提示**：直连 PyPI 下载非常慢，建议加清华镜像：
>
> ```bash
> uv tool install fal --index-url https://pypi.tuna.tsinghua.edu.cn/simple
> ```

验证安装：

```bash
fal --version   # 当前 1.80.0
fal --help
```

升级版本：

```bash
uv tool upgrade fal
```

## 认证

### 方式一：交互式登录（推荐日常使用）

```bash
fal auth login
```

会引导你在浏览器中授权，或粘贴 API Key（在 https://fal.ai/dashboard/keys 获取）。

```bash
fal auth whoami   # 查看当前登录身份
fal auth logout   # 登出
```

### 方式二：环境变量（推荐脚本/CI 使用）

```bash
export FAL_KEY="key_id:key_secret"
```

适合在自动化脚本、CI 或无法交互的环境中使用，优先级高于登录态。

## 常用命令

### 调用模型

```bash
# 直接调用模型端点，参数以 key=value 形式传入
fal api minimax/h3/text-to-video/lora \
  prompt="A white kitten chases a butterfly" \
  duration=5
```

参数以 `key=value` 形式传入（支持嵌套写法）。模型返回的 JSON 会直接打印到终端，如需保存产物文件，可通过 Python SDK 或 jq 处理输出。

### 队列管理

```bash
fal queue size <app_id>    # 查看应用队列中待处理请求数
fal queue flush <app_id>   # 清空应用队列中的所有待处理请求
```

> 注意：CLI 的 `queue` 子命令只有 `size` 和 `flush`。异步提交/查询请求状态请通过 `fal api` 调用 `/requests` 相关 REST 端点，或使用 Python SDK 的 `fal.queue`。

### 运行与部署

```bash
fal run <func_ref>                    # 同步运行一个 fal function
fal apps list                         # 列出团队/账户下的应用
fal deploy                            # 部署当前目录的应用（读取 pyproject.toml）
fal secrets set KEY value             # 管理应用密钥
fal doctor                            # 检查版本与环境信息
```

## 在本仓库中的使用场景

- **生成类操作**（生图 / 生视频 / 生音频）：`fal api <model_endpoint> key=value ...`，通用模式见上文「调用模型」
- 认证：`export FAL_KEY="$(grep '^FAL_API_KEY=' .env.local | cut -d= -f2-)"`，或直接 `fal auth login`

## 常见问题

| 问题 | 处理方式 |
| --- | --- |
| `fal` 命令找不到 | 确认 `~/.local/bin` 在 `PATH` 中；`uv tool` 默认装到这里 |
| 401/认证失败 | `fal auth whoami` 检查登录态，或确认 `FAL_KEY` 已正确导出 |
| 计费与限额 | 查看控制台 https://fal.ai/dashboard/billing |
