# infinite-canvas-bridge

把 [Infinite Canvas](https://canvas.best)（无限画布）的生成请求翻译为本机 `vidmuse` CLI 调用的本地桥。桥实现画布平台**内置的 OpenAI 方言端点**，因此画布侧是零脚本的标准渠道绑定；生图走同步等待，生视频走"提交 → 轮询 → 取文件"。

## 启动

```bash
npm install
npm run build
node dist/server.js        # 默认 http://127.0.0.1:8787（PORT 环境变量可覆盖）
```

开发模式：`npm run dev`（tsx watch）。仅监听 `127.0.0.1`，不会暴露到局域网。

前置条件：本机已安装并登录 `vidmuse` CLI（`vidmuse --version`、必要时 `vidmuse login`）。桥不持有任何密钥，vidmuse 的会话即凭证。

## 画布绑定 vidmuse 渠道

1. 打开画布 → 设置 → 渠道 → 新建渠道
2. `baseUrl` 填 `http://127.0.0.1:8787/v1`；`API Key` 随意填（桥忽略鉴权头）
3. 添加模型 → 点"获取"——桥会把 `vidmuse model list` 的 image/video 模型动态返回
4. 勾选需要的模型（如 `bytedance/seedream/v5/pro`、`seedance-2.5/frame_to_video`、`minimax/hailuo-h3`），按能力归类（image / video）

之后画布里正常建生成节点即可，无需给模型写脚本。

## FAL 渠道

FAL 不经桥，纯平台绑定 + 每模型脚本，见 [fal-scripts/README.md](fal-scripts/README.md)。

## 端点

| 方法与路径 | 说明 |
| --- | --- |
| `GET /health` | 连通性检查 |
| `GET /v1/models` | 代理 `vidmuse model list`，OpenAI 格式 `{data:[{id}]}` |
| `POST /v1/images/generations` | 文生图：JSON body `{model, prompt, ...}`，同步等待，返回 `{data:[{b64_json}]}` |
| `POST /v1/images/edits` | 图生图（multipart，参考图字段 `image` / `image[]`），本地路径经 CLI 自动上传 |
| `POST /v1/videos` | 创建视频任务（multipart，`mode=frames` 时 `first_frame`/`last_frame`，`mode=reference` 时 `image[]`/`video[]`/`audio[]`），返回 `{id, status:"pending"}` |
| `GET /v1/videos/{id}` | 轮询：`{status:"pending"\|"completed"\|"failed", url?}` |
| `GET /v1/videos/{id}/content` | 拉取完成的 mp4 文件流 |

CORS 白名单：`https://canvas.best`、`http://localhost:3000`、`http://127.0.0.1:3000`。

## 故障排查

- **画布报 fetch failed**：桥没启动，或浏览器页面到 `127.0.0.1:8787` 不通（本机防火墙）。
- **画布提示任务丢失/未知任务**：任务表在内存中，桥重启后旧任务失效，重新发起即可。
- **返回"vidmuse … 失败(3)"**：CLI 未登录或会话过期，运行 `vidmuse login`。
- **生成一直 pending**：`vidmuse model result <taskId>` 手动查询确认 CLI 侧状态。

## 付费与安全

- 生成一律由你在画布 UI 手动发起；桥不缓存、不排队、不自动重试。
- 桥只监听 loopback，日志仅含任务 id、模型名、状态，不含 prompt 全文。
- 临时文件（参考图、结果视频）在任务取走后清理。

## 测试

```bash
npm test        # vitest，18 个单测
npm run build   # tsc 构建检查
```
