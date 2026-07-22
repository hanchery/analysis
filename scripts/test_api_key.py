# -*- coding: utf-8 -*-
"""
测试 API Key 是否可用（SiliconFlow / OpenAI 兼容接口）

用法:
    python scripts/test_api_key.py                          # 从 key.txt 读取
    python scripts/test_api_key.py --key sk-xxx             # 直接传入
    python scripts/test_api_key.py --url https://... --model xxx  # 自定义

退出码:
    0  - Key 有效
    1  - Key 无效或请求失败
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import requests


DEFAULT_URL = "https://api.siliconflow.cn/v1/chat/completions"
DEFAULT_MODEL = "Pro/Qwen/Qwen2.5-7B-Instruct"
KEY_FILE = Path(__file__).resolve().parent.parent / "key.txt"

# ASCII-only symbols to avoid GBK encoding issues on Windows
PASS = "[PASS]"
FAIL = "[FAIL]"


def load_key() -> str:
    if KEY_FILE.is_file():
        return KEY_FILE.read_text(encoding="utf-8").strip()
    key = os.getenv("SILICONFLOW_API_KEY") or os.getenv("OPENAI_API_KEY")
    if key:
        return key
    print(f"ERROR: key.txt not found at {KEY_FILE}", file=sys.stderr)
    print("ERROR: Also checked env vars SILICONFLOW_API_KEY, OPENAI_API_KEY", file=sys.stderr)
    sys.exit(1)


def test_key(api_key: str, url: str, model: str) -> bool:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "OK"}],
        "max_tokens": 5,
    }

    print(f"Endpoint: {url}")
    print(f"Model:    {model}")
    print(f"Key:      {api_key[:16]}...")
    print()

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        print(f"HTTP {resp.status_code}", end="")

        if resp.status_code == 200:
            data = resp.json()
            reply = data["choices"][0]["message"]["content"]
            print(f"  Reply: {reply}")
            print(f"Response model field: {data.get('model', 'N/A')}")
            print()
            print(f" {PASS} API Key is VALID")
            return True
        else:
            try:
                err = resp.json()
                msg = str(err.get("error", {}).get("message", err))
            except Exception:
                msg = resp.text[:500]
            print()
            print(f" {FAIL} API Key rejected: {msg}")
            return False

    except requests.exceptions.Timeout:
        print()
        print(f" {FAIL} Request timed out (30s)")
        return False
    except requests.exceptions.ConnectionError as e:
        print()
        print(f" {FAIL} Connection failed: {e}")
        return False
    except Exception as e:
        print()
        print(f" {FAIL} Unexpected error: {e}")
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Test API Key availability")
    parser.add_argument("--key", help="API Key (default: read from key.txt)")
    parser.add_argument("--url", default=DEFAULT_URL, help=f"API endpoint (default: {DEFAULT_URL})")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"Model name (default: {DEFAULT_MODEL})")
    args = parser.parse_args()

    api_key = args.key or load_key()
    ok = test_key(api_key, args.url, args.model)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
