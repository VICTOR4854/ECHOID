from dataclasses import dataclass, field
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

@dataclass(frozen=True)
class Settings:
    key: str = field(default="", repr=False)
    model: str = "openai/gpt-oss-20b"
    per_minute: int = 10
    daily_calls: int = 80
    max_inflight: int = 3

    @classmethod
    def from_env(cls):
        def positive(name, default):
            val = int(os.getenv(name, str(default)))
            if val < 1:
                raise ValueError(f"{name} must be positive")
            return val

        return cls(key=os.getenv("GROQ_API_KEY", "").strip(),
                   model=os.getenv("GROQ_MODEL", cls.model),
                   per_minute=positive("ECHOID_RPM", cls.per_minute),
                   daily_calls=positive("ECHOID_DAILY_CALLS", cls.daily_calls),
                   max_inflight=positive("ECHOID_CONCURRENCY", cls.max_inflight))
