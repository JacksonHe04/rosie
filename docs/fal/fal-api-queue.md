# fal API / Queue 调用模式

> 适用于所有 fal 端点（生图 / 生视频 / 生音频）。官方文档：https://fal.ai/docs/model-endpoints/queue

## 认证

```bash
# Authorization header，Key 前缀固定
Authorization: Key $FAL_KEY
```

本仓库的 key 存于 `.env.local` 的 `FAL_API_KEY`，使用前导出为官方变量名：

```bash
export FAL_KEY="$(grep '^FAL_API_KEY=' .env.local | cut -d= -f2-)"
```

或直接 `fal auth login` 交互式登录。

## 同步调用（短任务：生图、TTS 等）

直接 POST 到 `queue.fal.run`，等待响应即返回结果：

```bash
curl -X POST https://queue.fal.run/fal-ai/flux/schnell \
  -H "Authorization: Key $FAL_KEY" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "a sunset over mountains"}'
```

也可用 CLI（参数以 `key=value` 传入）：

```bash
fal api fal-ai/flux/schnell prompt="a sunset over mountains"
```

## 队列异步调用（长任务：生视频、音乐等）

1. **提交**：`POST https://queue.fal.run/<model_id>`，响应含 `request_id` 与 `status_url` / `response_url`
2. **查状态**：`GET https://queue.fal.run/<model_id>/requests/<request_id>/status`（加 `?logs=1` 带日志）
3. **取结果**：`GET https://queue.fal.run/<model_id>/requests/<request_id>/response`
4. **取消**：`PUT https://queue.fal.run/<model_id>/requests/<request_id>/cancel`
5. **流式状态**：`GET .../requests/<request_id>/status/stream`（SSE，直到完成）
6. **Webhook**：提交时加 `?fal_webhook=<url>`，完成后 fal 会 POST 结果到该地址

## 参考素材上传（本地文件 → fal 托管 URL）

生成调用的参考图 / 首帧等输入需要先上传到 fal storage，拿到 `fal.media` URL 后填入对应参数（如 `image_url`）。

**推荐方式：`fal_client.upload_file()`**（模型输入走的标准 storage 通道）：

```python
# python3（fal_client 已装，1.0.0）
import fal_client
url = fal_client.upload_file("/tmp/example-scene.jpg")
# → https://v3b.fal.media/files/.../example-scene.jpg
```

URL 可直接作为后续生成调用的输入参数，上传后用 `curl -sI` 验证可访问即可。

### 两个坑（实测）

- **`fal files upload` CLI 走不通**：账号 key 会报 `Insufficient permissions`（提示需要 serverless 权限），切回 `FAL_HOST=api.fal.ai` 也一样。不要用它，直接走 `fal_client`。
- **文件名不能含非 ASCII 字符**：中文文件名（如 `示例场景.jpg`）会让上传初始化请求报 `'ascii' codec can't encode` 错误。先复制成 ASCII 文件名再传（远端路径由 fal 自动生成，无需手动指定）。

```bash
cp "assets/camera/示例场景.jpg" /tmp/example-scene.jpg
```

## 输出产物

- 产物统一是文件 URL（`https://v3.fal.media/files/...`），用 `curl -o` 下载即可
- 常见字段：生图 `images[].url`、生视频 `video.url`、音频 `audio.url`

## 注意事项

- **计费与限额**：https://fal.ai/dashboard/billing
- 401：检查 `FAL_KEY` 是否导出、`fal auth whoami` 登录态
- 模型清单：https://fal.ai/models（按 categories 过滤：text-to-image / text-to-video / text-to-audio / text-to-music）
