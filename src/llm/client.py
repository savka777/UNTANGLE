"""Gemini LLM client with budget tracking, logging, and marathon-grade retry logic."""

import json
import os
import random
import re
import time
from typing import Any, Literal

from google import genai
from google.genai import types

from src.checkpoint.budget import BudgetTracker
from src.logging.logger import Logger


class BudgetExhaustedError(Exception):
    """Raised when the budget is exhausted and no more LLM calls can be made."""


class LLMClient:
    """Wraps google.genai SDK with budget tracking, structured logging, and retry.

    Built for marathon runs: handles rate limits, transient failures, and budget
    gates so the outer loop can run for hours/days without manual intervention.

    Uses Gemini 3 Pro features:
    - thinking_level: "high" for complex reasoning, "low" for simple/fast tasks
    - temperature 1.0 (Gemini 3 recommended default — lower causes looping)
    - thought signatures circulated automatically for multi-turn coherence
    """

    DEFAULT_MODEL = "gemini-3-pro-preview"
    MAX_RETRIES = 10
    MAX_BACKOFF_SECONDS = 300  # 5 minutes

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        budget_tracker: BudgetTracker | None = None,
        logger: Logger | None = None,
        agent_name: str = "unknown",
    ) -> None:
        api_key = os.environ.get("GOOGLE_API_KEY", "")
        if not api_key:
            raise ValueError("GOOGLE_API_KEY environment variable is not set")

        self._client = genai.Client(api_key=api_key)
        self.model = model
        self.budget = budget_tracker or BudgetTracker()
        self.logger = logger or Logger(name="llm-client")
        self.agent_name = agent_name

    def _backoff_delay(self, attempt: int) -> float:
        """Exponential backoff with jitter: 1s, 2s, 4s, ... capped at MAX_BACKOFF_SECONDS."""
        base = min(2**attempt, self.MAX_BACKOFF_SECONDS)
        jitter = random.uniform(0, base * 0.5)
        return base + jitter

    def _is_retryable(self, exc: Exception) -> bool:
        """Check if an exception is retryable (rate limit or transient)."""
        exc_str = str(exc).lower()
        # Rate limit / resource exhausted
        if "429" in exc_str or "resource exhausted" in exc_str or "rate limit" in exc_str:
            return True
        # Transient / connection errors
        if any(
            kw in exc_str
            for kw in ("timeout", "connection", "unavailable", "503", "500", "502", "504")
        ):
            return True
        return False

    def generate(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 1.0,
        max_output_tokens: int = 16384,
        thinking_level: Literal["low", "high"] = "high",
    ) -> str:
        """Generate text from Gemini.

        Pre-checks budget, retries on transient errors, records usage.
        Raises BudgetExhaustedError if budget is exhausted.

        Args:
            prompt: The input prompt
            system_instruction: Optional system instruction
            temperature: Sampling temperature (Gemini 3 recommends 1.0)
            max_output_tokens: Maximum output tokens (up to 64k)
            thinking_level: "high" for complex reasoning, "low" for simple/fast tasks
        """
        # Pre-flight budget check (rough estimate)
        estimated_tokens = len(prompt) // 4 + max_output_tokens
        if not self.budget.can_afford(estimated_tokens=estimated_tokens):
            raise BudgetExhaustedError(
                f"Budget exhausted: {self.budget.total_tokens:,} tokens used, "
                f"{self.budget.tokens_remaining:,} remaining"
            )

        config = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            thinking_config=types.ThinkingConfig(thinking_level=thinking_level),
        )
        if system_instruction:
            config.system_instruction = system_instruction

        last_exc: Exception | None = None
        for attempt in range(self.MAX_RETRIES):
            try:
                start = time.time()
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=config,
                )
                duration_ms = (time.time() - start) * 1000

                # Extract text
                text = response.text or ""

                # Extract usage
                tokens_in = 0
                tokens_out = 0
                if response.usage_metadata:
                    tokens_in = response.usage_metadata.prompt_token_count or 0
                    tokens_out = response.usage_metadata.candidates_token_count or 0

                cost = self.budget.estimate_cost(tokens_in, tokens_out, model=self.model)
                self.budget.record_usage(
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost=cost,
                    agent=self.agent_name,
                    model=self.model,
                )
                self.logger.log_llm_call(
                    agent=self.agent_name,
                    prompt=prompt,
                    response=text,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost=cost,
                    duration_ms=duration_ms,
                    model=self.model,
                )

                return text

            except BudgetExhaustedError:
                raise
            except Exception as e:
                last_exc = e
                if self._is_retryable(e) and attempt < self.MAX_RETRIES - 1:
                    delay = self._backoff_delay(attempt)
                    self.logger.warning(
                        f"Retryable error (attempt {attempt + 1}/{self.MAX_RETRIES}): {e}. "
                        f"Retrying in {delay:.1f}s"
                    )
                    time.sleep(delay)
                    continue
                raise

        raise last_exc  # type: ignore[misc]

    def generate_json(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 1.0,
        thinking_level: Literal["low", "high"] = "high",
    ) -> Any:
        """Generate a JSON response from Gemini.

        Appends a JSON-only instruction to the prompt, strips markdown fences,
        and parses with json.loads().
        """
        json_prompt = (
            prompt + "\n\nRespond with valid JSON only. No markdown, no explanation."
        )
        raw = self.generate(
            prompt=json_prompt,
            system_instruction=system_instruction,
            temperature=temperature,
            thinking_level=thinking_level,
        )

        # Strip markdown code fences if present
        cleaned = raw.strip()
        cleaned = re.sub(r"^```(?:json)?\s*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```\s*$", "", cleaned)
        cleaned = cleaned.strip()

        return json.loads(cleaned)
