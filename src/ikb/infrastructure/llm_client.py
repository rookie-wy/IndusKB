import litellm
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from pybreaker import CircuitBreaker, CircuitBreakerError
from ikb.core.config import settings
from ikb.core.exceptions import LLMException
import logging

logger = logging.getLogger(__name__)

breaker = CircuitBreaker(
    fail_max=5,
    reset_timeout=60,
    name="llm_breaker"
)

class LLMClient:
    def __init__(self, model: str = None):
        base_model = model or settings.LITELLM_MODEL
        # 自动添加 provider 前缀
        if "deepseek" in base_model and not base_model.startswith("deepseek/"):
            self.model = f"deepseek/{base_model}"
        else:
            self.model = base_model
        litellm.api_key = settings.OPENAI_API_KEY
        if "deepseek" in self.model:
            litellm.deepseek_key = settings.OPENAI_API_KEY

    @breaker
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((LLMException, CircuitBreakerError)),
        reraise=True
    )
    def completion(self, messages: list, temperature=0.1, max_tokens=1000, response_format=None, **kwargs):
        try:
            response = litellm.completion(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
                api_key=settings.OPENAI_API_KEY,
                **kwargs
            )
            return response
        except CircuitBreakerError:
            logger.warning("LLM circuit breaker open")
            return self._fallback(messages)
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            raise LLMException(f"LLM error: {str(e)}")

    def _fallback(self, messages):
        for backup_model in settings.LLM_BACKUP_MODELS:
            if backup_model == self.model:
                continue
            try:
                return litellm.completion(model=backup_model, messages=messages)
            except Exception as e:
                logger.error(f"Backup model {backup_model} failed: {e}")
        raise LLMException("All LLM models failed")