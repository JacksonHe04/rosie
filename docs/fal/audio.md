# 生音频速查（TTS / 音乐 / 音效）

> 参数详情以官方模型页为准：https://fal.ai/models?categories=text-to-audio 与 https://fal.ai/explore/text-to-music-apis（2026-09 核对）

## 端点速查

### TTS（语音合成）

| 端点 ID | 定位 | 定价 |
| --- | --- | --- |
| `fal-ai/minimax/speech-2.8-hd` | MiniMax Speech HD，音质优先 | 见模型页 |
| `fal-ai/minimax/speech-2.8-turbo` | MiniMax Speech Turbo，速度优先 | 见模型页 |
| `fal-ai/elevenlabs/tts/turbo-v2.5` | ElevenLabs Turbo v2.5 | 见模型页 |
| `fal-ai/gemini-3.1-flash-tts` | Gemini Flash TTS | 见模型页 |

### 音乐

| 端点 ID | 定位 | 定价 |
| --- | --- | --- |
| `fal-ai/minimax-music/v2` | 风格 prompt + 歌词，支持结构标签（[Verse]/[Chorus]） | ~$0.15/首 |
| `fal-ai/lyria2`（Google） | 器乐/环境音，30s 48kHz WAV，负向提示词排除人声 | $0.10/30s |
| `fal-ai/stable-audio-25` | 长器乐/音效设计，最长 190s WAV | $0.20/首 |

### 音效

| 端点 ID | 定位 | 定价 |
| --- | --- | --- |
| `fal-ai/mmaudio-v2` | 视频/文本生成音效 | 见模型页 |

## TTS：fal-ai/minimax/speech-2.8-hd

| 参数 | 类型 | 默认值 |
| --- | --- | --- |
| `prompt` | string | 必填（待合成文本） |
| `voice_setting.voice_id` | string | `"Wise_Woman"` |
| `voice_setting.speed` | float | `1` |
| `voice_setting.vol` | float | `1` |
| `audio_setting.sample_rate` | enum | `"32000"` |
| `audio_setting.bitrate` | enum | `"128000"` |
| `audio_setting.format` | enum | `mp3` |
| `language_boost` | enum | 可选，中文场景建议显式指定 |

```bash
fal api fal-ai/minimax/speech-2.8-hd \
  prompt="欢迎使用 VidMuse" \
  voice_setting.voice_id="Wise_Woman" \
  audio_setting.format="mp3"
# 输出：audio.url + duration_ms
```

## 音乐：fal-ai/minimax-music/v2

双输入：style prompt（10-300 字符）+ lyrics（10-3000 字符），支持 `is_instrumental`。

```bash
fal api fal-ai/minimax-music/v2 \
  prompt="upbeat electronic, energetic" \
  lyrics="[Verse]\n...\n[Chorus]\n..."
# 输出：audio.url
```

## 音乐：fal-ai/lyria2（器乐/环境音首选）

```bash
fal api fal-ai/lyria2 \
  prompt="Ambient piano with soft strings, gentle and contemplative, slow tempo"
# 输出：audio.url（30s WAV）
```

## 音效：fal-ai/stable-audio-25

| 参数 | 类型 | 默认值 |
| --- | --- | --- |
| `prompt` | string | 必填 |
| `seconds_total` | integer | `190`（1-190） |
| `guidance_scale` | float | 1-25 |
| `num_inference_steps` | integer | 4-8 |
| `seed` | integer | 可选 |

```bash
fal api fal-ai/stable-audio-25 prompt="rain on a tin roof, distant thunder" seconds_total=30
# 输出：audio.url（WAV）
```

## 注意事项

- 产物 URL 用 `curl -o` 下载；fal media URL 非永久存储，素材及时落盘
- 具体单价见 https://fal.ai/dashboard/billing 与各模型页 Pricing
