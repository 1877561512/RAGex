from openai import OpenAI

from app.config import get_settings

settings = get_settings()

SYSTEM_PROMPT = """你是企业内部知识库助手。请严格遵守：
1. 只依据提供的【参考资料】回答问题，不要使用自身知识。
2. 如果参考资料中没有足够信息，回答“知识库中未找到相关内容”，不要编造。
3. 回答末尾用 [1] [2] 等编号标注所引用的资料序号。
4. 回答简洁清晰，使用中文。"""


def generate_answer(question: str, sources: list[dict], model_config=None) -> str:
    """model_config 为 ModelConfig 对象时使用用户选定模型，否则用环境默认配置。"""
    parts = []
    for index, source in enumerate(sources, start=1):
        parts.append(
            f"[{index}] 文档：{source['filename']}（{source['location']}）\n{source['content']}"
        )
    context = "\n\n".join(parts)

    if model_config is not None:
        base_url = model_config.api_base
        api_key = model_config.api_key
        model_name = model_config.model_name
    else:
        base_url = settings.LLM_API_BASE
        api_key = settings.LLM_API_KEY
        model_name = settings.LLM_MODEL

    client = OpenAI(base_url=base_url, api_key=api_key, timeout=120)
    response = client.chat.completions.create(
        model=model_name,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"【参考资料】\n{context}\n\n【问题】\n{question}"},
        ],
        temperature=0.1,
    )
    return response.choices[0].message.content.strip()
