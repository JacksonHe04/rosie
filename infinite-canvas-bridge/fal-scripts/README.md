# FAL 渠道模型脚本

在画布（canvas.best）通过"自定义模型脚本"直连 fal.ai，无需任何本地服务。

## 绑定步骤

1. 打开画布 → 设置 → 渠道 → 新建渠道
2. `baseUrl` 填 `https://fal.run`（脚本内自行拼接 queue 地址，此处仅作占位）
3. `API Key` 填 FAL_KEY（存浏览器本地 IndexedDB，不经任何服务器）
4. 添加模型：**手动输入** fal 的端点路径作为模型 ID（不是 VidMuse 的模型名），例如：
   - 生图：`fal-ai/bytedance/seedream/v4/text-to-image`（或对应 edit 端点）
   - 生视频：`fal-ai/bytedance/seedance/v1/pro/fast/image-to-video`
   - 生视频：`fal-ai/minimax/hailuo-2.3/pro/image-to-video`
   - 具体可用端点以 [fal.ai/models](https://fal.ai/models) 为准
5. 在该模型上点"脚本"→ 打开模型脚本编辑器 → 粘贴本目录对应脚本 → 保存
6. 归类能力（image / video）

## 脚本与模型对应

| 脚本 | 用途 | fal 字段说明 |
| --- | --- | --- |
| `seedream-image.js` | 生图（同步端点 `fal.run`） | 多图参考走 `image_urls`（dataURL 直接可用） |
| `seedance-f2v-video.js` | 生视频（队列） | 参考图走 `image_urls`，轮询 `status_url` 至 `COMPLETED` 后取 `response_url` 的 `video.url` |
| `hailuo-ref-video.js` | 生视频（队列，单参考图） | 参考图走 `image_url`（取画布第一张） |

所有脚本统一用 `Authorization: Key <FAL_KEY>` 头（fal 要求 `Key` 前缀，平台默认注入的是 `Bearer`，故脚本内覆盖）。

## 注意

- 生成是付费操作，单价见 fal 模型页与 fal billing 控制台；发起前自行确认。
- 视频脚本轮询超时 15 分钟（`timeoutMs: 900000`），超时可重试。
- fal 模型端点的请求/响应字段可能随版本调整，报"未找到 xx 字段"时到 fal 模型页 API 标签核对字段名。
