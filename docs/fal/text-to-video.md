# 生视频速查（Text-to-Video）

> 参数详情以官方模型页为准：https://fal.ai/models?categories=text-to-video（2026-09 核对）
> 视频生成耗时长（分钟级），**一律走队列异步模式**，见 [fal-api-queue.md](fal-api-queue.md)。

## 端点速查

| 端点 ID | 定位 | 特点 |
| --- | --- | --- |
| `minimax/h3/text-to-video` | MiniMax H3 文生视频 | 默认 5s / 2K / 16:9，自带 prompt 扩写 |
| `minimax/h3-max/text-to-video` | H3 Max | 更高质量档位 |
| `bytedance/seedance-2.0/text-to-video` | Seedance 2.0 | 480p-4K，4-15s 自动时长，默认带音频 |
| `bytedance/seedance-2.0/fast/text-to-video` | Seedance 2.0 Fast | 快速/廉价档 |
| `xai/grok-imagine-video/v1.5/text-to-video` | Grok Imagine 1.5 | 备选 |

各系列通常也有 `image-to-video` 变体（首帧参考），需要时在模型目录中查找同名端点。

## minimax/h3/text-to-video

| 参数 | 类型 | 默认值 |
| --- | --- | --- |
| `prompt` | string | 必填 |
| `duration` | integer | `5` |
| `resolution` | enum | `"2K"` |
| `aspect_ratio` | enum | `"16:9"` |
| `prompt_expansion_mode` | enum | `"balanced"` |
| `enable_safety_checker` | boolean | `true` |

```bash
fal api minimax/h3/text-to-video \
  prompt="A white kitten chases a butterfly, cinematic" \
  duration=5 aspect_ratio="16:9"
# 输出：video.url + expanded_prompt
```

## bytedance/seedance-2.0/text-to-video

| 参数 | 类型 | 默认值 |
| --- | --- | --- |
| `prompt` | string | 必填 |
| `resolution` | enum | `"720p"`（480p/720p/1080p/4k） |
| `duration` | enum | `"auto"`（auto 或 4-15s） |
| `aspect_ratio` | enum | `"auto"`（auto/21:9/16:9/4:3/1:1/3:4/9:16） |
| `generate_audio` | boolean | `true` |
| `bitrate_mode` | enum | `"standard"`（standard/high） |

```bash
fal api bytedance/seedance-2.0/text-to-video \
  prompt="..." resolution="1080p" duration="5" aspect_ratio="16:9"
# 输出：video.url + seed
```

## 异步队列流程（curl 最小示例）

```bash
# 1. 提交
RESP=$(curl -s -X POST https://queue.fal.run/minimax/h3/text-to-video \
  -H "Authorization: Key $FAL_KEY" -H "Content-Type: application/json" \
  -d '{"prompt": "...", "duration": 5}')
RID=$(echo "$RESP" | jq -r .request_id)

# 2. 轮询状态（直到 status == COMPLETED）
curl -s "https://queue.fal.run/minimax/h3/text-to-video/requests/$RID/status" \
  -H "Authorization: Key $FAL_KEY"

# 3. 取结果
curl -s "https://queue.fal.run/minimax/h3/text-to-video/requests/$RID/response" \
  -H "Authorization: Key $FAL_KEY" | jq -r .video.url
```

## 注意事项

- 产物 URL 用 `curl -o` 下载；fal media URL 非永久存储，成片素材及时落盘（本仓库 .gitignore 已排除 `*.mp4`，产物放本地不入库）
- 长任务建议轮询间隔 ≥5s，或提交时加 `?fal_webhook=` 回调
- 具体单价见 https://fal.ai/dashboard/billing 与各模型页 Pricing
