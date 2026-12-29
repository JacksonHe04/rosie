# ROSIE — 本地工作区约定（本文件已 gitignore，不入公开仓）

本仓库本身是公开的 **Rosie** Skill（去 SaaS、去 Harness 的 Video Agent Infra，无内置 Harness Loop，任意 Agent Harness 均可加载 `SKILL.md` 使用）。

## 本地模型调用路由（仅本机生效）

- **首选调用通道**：本地制作视频项目时，优先使用 **`$sand-maas`** 技能调用多模态模型 API（生图、生视频、参考图/首尾帧生视频、TTS、声音复刻、音乐、音频理解等）。
- **公开仓红线**：本仓库对外公开（`JacksonHe04/rosie`），`SKILL.md`、`README.md`、`references/`、`scripts/`、`assets/` 中**一律不提及 Sand、MaaS、公司内部模型名或私有路径**，保持完全通用的 Video Agent Infra 定位。
- **生成前确认**：任何会产生模型调用费用或批量出片的请求，发起前必须经用户确认。

## 本地项目目录（已 gitignore）

所有具体视频项目放在 `/projects/<slug>/` 下（本地保留，不提交到公开仓），支持多类型创作：
- `projects/260914-rosie/` — 首个 MV 项目
- 后续扩展：咕嘎动画主题、MV 类型、短剧类型等

## 历史归档位置

- 原 `infinite-canvas-0.18.0` 与 `infinite-canvas-bridge` 源码已迁至上级卫星目录 `../../_satellites/`。
- 早期历史提交已归档于私有仓 `JacksonHe04/rosie-archive`。
