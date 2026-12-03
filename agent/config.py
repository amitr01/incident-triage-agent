"""LLM factory. Kept in one place so nodes never read env vars themselves."""
from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain_core.rate_limiters import InMemoryRateLimiter

load_dotenv()


def get_llm():
    """Gemini chat model, or None if no API key is set (offline mode)."""
    if not os.getenv("GOOGLE_API_KEY"):
        return None

    from langchain_google_genai import ChatGoogleGenerativeAI

    rps = float(os.getenv("LLM_REQUESTS_PER_SECOND", "0.15"))
    return ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", "gemini-flash-latest"),
        temperature=0,            # classification should be repeatable
        retries=3,                # rides out the odd 429 / 503
        rate_limiter=InMemoryRateLimiter(requests_per_second=rps, max_bucket_size=1),
    )
