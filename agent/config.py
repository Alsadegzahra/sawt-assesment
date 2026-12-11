"""Settings read from .env (see .env.example). The API key itself is read by the OpenAI client."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    llm_model: str
    llm_timeout_s: float
    llm_max_retries: int
    llm_reasoning_effort: str
    caller_phone: str  # mock caller ID (a real call system knows the number)
    mock_time: str  # "23:30" = fixed clock for opening hours; "" = real Riyadh time


def load_settings() -> Settings:
    load_dotenv()  # copies .env into os.environ (does not overwrite variables already set)
    return Settings(
        llm_model=os.getenv("LLM_MODEL", "gpt-6.2-sol"),
        llm_timeout_s=float(os.getenv("LLM_TIMEOUT_S", "10")),
        llm_max_retries=int(os.getenv("LLM_MAX_RETRIES", "1")),
        # Low effort keeps replies fast enough for a phone call; raise it if tool use is weak.
        llm_reasoning_effort=os.getenv("LLM_REASONING_EFFORT", "low"),
        caller_phone=os.getenv("MOCK_CALLER_ID", "+966500000001").strip(),
        mock_time=os.getenv("MOCK_TIME", "").strip(),
    )
