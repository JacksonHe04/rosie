# ROSIE

我们会调用图像/视频生成类模型 API，以及 FFmpeg，来实现从 0 到 1 的优质视频制作。

以 `projects/<project-name>` 存放各自的视频项目素材与分镜（`/projects/` 已 gitignore，仅留本地）。

## fal.ai

- 凭证：`FAL_API_KEY` 在 `.env.local`（已 gitignore，模板见 `.env.example`）；调 API/CLI 前导出为 `FAL_KEY`（见 [fal-api-queue.md](docs/fal/fal-api-queue.md)）。
- CLI：`fal` 已通过 `uv tool` 安装（安装/升级/用法见 [fal-cli-guide.md](docs/fal/fal-cli-guide.md)）。
- 文档（[docs/fal/](docs/fal/)）：
  - [fal API / Queue 调用模式](docs/fal/fal-api-queue.md) — 认证、同步/队列异步、webhook
  - [生图速查](docs/fal/text-to-image.md) — FLUX / Nano Banana Pro 等
  - [生视频速查](docs/fal/text-to-video.md) — MiniMax H3 / Seedance 等，长任务走队列
  - [生音频速查](docs/fal/audio.md) — TTS / 音乐 / 音效
- 生成类操作统一走 vidmuse CLI（模型偏好见下）；**任何生成请求发起前必须经用户确认**。
- 模型偏好：生成统一走 vidmuse CLI（本地文件自动上传、`--async` 轮询）；生图优先 `bytedance/seedream/v5/pro`（多图参考、人物一致性好），生视频优先 `seedance-2.5/frame_to_video`；MP4 重生成用 `minimax/hailuo-h3`（ref2video）。fal 直连仅作备选。
- 付费操作注意控制量，单价见各模型页与 billing 控制台。

## 模型选型

- 生图优先使用 `bytedance/seedream/v5/pro`（vidmuse CLI，多图参考、人物一致性好）
- 生视频优先使用 `seedance-2.5/frame_to_video`；MP4 重生成用 `minimax/hailuo-h3`（ref2video）

## 目录结构

- infinite-canvas-0.18.0/: 无限画布完整开源代码