# 生图速查（Text-to-Image）

> 参数详情以官方模型页为准：https://fal.ai/models?categories=text-to-image（2026-09 核对）

## 端点速查

| 端点 ID | 定位 | 特点 |
| --- | --- | --- |
| `fal-ai/flux/schnell` | 快速/廉价 | 4 步蒸馏，适合草稿、批量 |
| `fal-ai/flux-2-pro` | 高质量通用 | FLUX.2 pro 版 |
| `fal-ai/nano-banana-pro` | 编辑/多图参考 | Gemini 图像系，支持 1K/2K/4K 分辨率 |
| `openai/gpt-image-2` | OpenAI 系备选 | |
| `alibaba/qwen-image-3/text-to-image` | 中文场景备选 | |
| `xai/grok-imagine-image/quality/text-to-image` | Grok 系备选 | |

## fal-ai/flux/schnell

| 参数 | 类型 | 默认值 |
| --- | --- | --- |
| `prompt` | string | 必填 |
| `image_size` | enum | `landscape_4_3` |
| `num_images` | integer | `1` |
| `num_inference_steps` | integer | `4` |
| `guidance_scale` | float | `3.5` |
| `output_format` | enum | `jpeg` |
| `seed` | integer | 无 |
| `enable_safety_checker` | boolean | `true` |

```bash
fal api fal-ai/flux/schnell \
  prompt="a white kitten chases a butterfly, cinematic" \
  image_size="landscape_16_9" num_images=2
# 输出：images[].url
```

## fal-ai/flux-2-pro

| 参数 | 类型 | 默认值 |
| --- | --- | --- |
| `prompt` | string | 必填 |
| `image_size` | enum | `landscape_4_3` |
| `seed` | integer | 无 |
| `safety_tolerance` | enum | `"2"` |
| `output_format` | enum | `jpeg` |

```bash
fal api fal-ai/flux-2-pro prompt="..." image_size="landscape_16_9"
# 输出：images[].url + seed
```

## fal-ai/nano-banana-pro

支持图像编辑（传参考图）与 system_prompt 引导。

| 参数 | 类型 | 默认值 |
| --- | --- | --- |
| `prompt` | string | 必填 |
| `aspect_ratio` | enum | `"1:1"` |
| `resolution` | enum | `"1K"`（可选 2K/4K） |
| `num_images` | integer | `1` |
| `output_format` | enum | `png` |
| `system_prompt` | string | `""` |

```bash
fal api fal-ai/nano-banana-pro \
  prompt="把这张图改成黄昏色调" \
  aspect_ratio="16:9" resolution="2K"
# 输出：images[].url + description
```

## 注意事项

- 产物 URL 用 `curl -o` 下载；fal media URL 非永久存储，需要保留的素材及时落盘
- 具体单价见 https://fal.ai/dashboard/billing 与各模型页 Pricing
