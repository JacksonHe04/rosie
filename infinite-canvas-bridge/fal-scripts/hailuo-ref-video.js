/**
 * 生视频：MiniMax Hailuo（fal 队列，图生视频 / ref2video）
 *
 * 渠道绑定：模型 ID 填 fal 的端点路径（如 fal-ai/minimax/hailuo-2.3/pro/image-to-video），
 * API Key 填 FAL_KEY。
 * 参考图：画布第一张参考图进 image_url（hailuo 为单参考图字段）。
 * 流程：POST 提交 → 轮询 status_url 至 COMPLETED → 从 response_url 取 video.url。
 * 返回：视频 URL 字符串（平台自动拉取并落盘）。
 */
async function generateVideo({ prompt, images, params, model, apiKey, http, poll }) {
    const headers = { Authorization: `Key ${apiKey}` };
    const submit = await http.post(
        `https://queue.fal.run/${model}`,
        {
            prompt,
            ...(images && images.length ? { image_url: images[0] } : {}),
            ...(params?.generate_audio !== undefined ? { generate_audio: Boolean(params.generate_audio) } : {}),
        },
        { headers },
    );
    if (!submit?.status_url) throw new Error("hailuo 提交响应中未找到 status_url");
    const status = await poll(
        () => http.get(submit.status_url, { headers }),
        (s) => (s?.status === "COMPLETED" ? s : null),
        { intervalMs: 3000, timeoutMs: 900000 },
    );
    const result = status?.response_url ? await http.get(status.response_url, { headers }) : null;
    const videoUrl = result?.video?.url;
    if (!videoUrl) throw new Error("hailuo 队列结果中未找到 video.url");
    return videoUrl;
}
return await generateVideo({ prompt, images, params, model, apiKey, http, poll });
