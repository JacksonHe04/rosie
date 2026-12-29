/**
 * 生视频：Seedance frame_to_video（fal 队列）
 *
 * 渠道绑定：模型 ID 填 fal 的端点路径（如 fal-ai/bytedance/seedance/v1/pro/fast/image-to-video
 * 或其他 seedance 端点），API Key 填 FAL_KEY。
 * 参考图：首帧/参考图以 dataURL 直接进 image_urls（dataURL 可直接提交，无需先上传）。
 * 流程：POST 提交 → 轮询 status_url 至 COMPLETED → 从 response_url 取 video.url。
 * 返回：视频 URL 字符串（平台自动拉取并落盘）。
 */
async function generateVideo({ prompt, images, params, model, apiKey, http, poll }) {
    const headers = { Authorization: `Key ${apiKey}` };
    const submit = await http.post(
        `https://queue.fal.run/${model}`,
        {
            prompt,
            ...(images && images.length ? { image_urls: images } : {}),
            ...(params?.seconds ? { duration: Number(params.seconds) } : {}),
            ...(params?.generate_audio !== undefined ? { generate_audio: Boolean(params.generate_audio) } : {}),
        },
        { headers },
    );
    if (!submit?.status_url) throw new Error("seedance 提交响应中未找到 status_url");
    const status = await poll(
        () => http.get(submit.status_url, { headers }),
        (s) => (s?.status === "COMPLETED" ? s : null),
        { intervalMs: 3000, timeoutMs: 900000 },
    );
    const result = status?.response_url ? await http.get(status.response_url, { headers }) : null;
    const videoUrl = result?.video?.url;
    if (!videoUrl) throw new Error("seedance 队列结果中未找到 video.url");
    return videoUrl;
}
return await generateVideo({ prompt, images, params, model, apiKey, http, poll });
