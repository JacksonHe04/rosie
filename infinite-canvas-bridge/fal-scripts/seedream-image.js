/**
 * 生图：Seedream（fal 同步端点）
 *
 * 渠道绑定：模型 ID 填 fal 的端点路径（如 fal-ai/bytedance/seedream/v4/text-to-image
 * 或对应的 edit 端点），API Key 填 FAL_KEY。
 * 参考图：画布接入的参考图以 dataURL 直接进 image_urls（edit 端点多图参考）。
 * 返回：图片 URL 字符串（平台自动拉取并展示）。
 */
async function generateImage({ prompt, images, params, model, apiKey, http }) {
    const headers = { Authorization: `Key ${apiKey}` };
    const body = {
        prompt,
        ...(params?.count ? { num_images: Number(params.count) } : {}),
        ...(images && images.length ? { image_urls: images } : {}),
    };
    const result = await http.post(`https://fal.run/${model}`, body, { headers });
    const url = result?.images?.[0]?.url;
    if (!url) throw new Error("seedream 响应中未找到 images[0].url");
    return url;
}
return await generateImage({ prompt, images, params, model, apiKey, http });
