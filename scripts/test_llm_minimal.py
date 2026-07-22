# -*- coding: utf-8 -*-
"""
最小化 LLM 调用验证脚本 —— 走项目真实调用链。

通过项目 Config + litellm 发起一次简单对话，
验证 SiliconFlow (Channels 模式) 配置是否正确。

用法:
    python scripts/test_llm_minimal.py

退出码:
    0 - LLM 调用成功
    1 - LLM 调用失败
"""
from __future__ import annotations

import logging
import os
import sys

# 注入项目根目录到 sys.path
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# 必须早于 litellm import 设置，避免 logfire/otlp 干扰
os.environ["LITELLM_LOG"] = "WARNING"
os.environ["LITELLM_LOG_LEVEL"] = "WARNING"

import litellm
from litellm import Router
from src.config import get_config, get_configured_llm_models

# 关闭 litellm 调试日志
logging.getLogger("LITELLM").setLevel(logging.WARNING)

MODEL = "openai/deepseek-ai/DeepSeek-V3.2"
MESSAGES = [
    {"role": "system", "content": "你是一个验证助手，只回复 OK 或 FAIL。"},
    {"role": "user", "content": "回复 OK"},
]
MAX_TOKENS = 10
TIMEOUT = 30


def main() -> int:
    print("=" * 50)
    print("LLM 最小验证 - SiliconFlow (Channels 模式)")
    print("=" * 50)

    # 1. 加载项目配置
    config = get_config()
    print(f"[Config] LITELLM_MODEL:         {config.litellm_model}")
    print(f"[Config] LLM_CHANNELS:           {config.llm_channel_names}")
    print(f"[Config] LLM models source:      {config.llm_models_source}")

    # 2. 构建项目级 Router（与 analyzer.py / agent 共享相同配置路径）
    model_list = config.llm_model_list
    if not model_list:
        print("[FAIL]  llm_model_list 为空，请检查 Channels 配置")
        return 1

    print(f"[Config] Model list entries:     {len(model_list)}")
    for m in model_list:
        print(f"         - {m.get('model_name', '?')} -> {m.get('litellm_params', {}).get('model', '?')}")

    router = Router(model_list=model_list)
    configured_models = get_configured_llm_models(model_list)
    print(f"[Config] Router models:          {configured_models}")
    print()

    # 3. 通过 Router 发起请求（与项目真实调用链一致）
    model_to_try = configured_models[0] if configured_models else MODEL
    print(f"[Call]  Model: {model_to_try}")
    print(f"[Call]  Messages: {len(MESSAGES)}")
    print(f"[Call]  Max tokens: {MAX_TOKENS}")
    print()

    try:
        response = router.completion(
            model=model_to_try,
            messages=MESSAGES,
            max_tokens=MAX_TOKENS,
            temperature=0.0,
            timeout=TIMEOUT,
        )
    except Exception as e:
        print(f"[FAIL]  LLM 调用异常: {e}")
        return 1

    # 4. 检查响应
    status = response.choices[0].finish_reason
    content = (response.choices[0].message.content or "").strip()
    usage = response.usage

    print(f"[Result] Finish reason: {status}")
    print(f"[Result] Content:       {content}")
    print(f"[Result] Model used:    {response.model}")
    print(f"[Result] Prompt tokens: {usage.prompt_tokens if usage else 'N/A'}")
    print(f"[Result] Output tokens:  {usage.completion_tokens if usage else 'N/A'}")
    print(f"[Result] Total tokens:  {usage.total_tokens if usage else 'N/A'}")
    print()

    if status == "stop" and content:
        print("[PASS] LLM 调用成功！")
        return 0
    else:
        print(f"[FAIL]  状态异常: status={status}, content={content}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
