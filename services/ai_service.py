"""
Централизованный модуль работы с искусственным интеллектом (AIService).

Поддерживает:
- Основную модель gpt-4o-mini через официальный асинхронный клиент OpenAI API;
- Передачу system prompt, истории сообщений (context window) и user prompt;
- Точный подсчёт расхода токенов (prompt_tokens, completion_tokens, total_tokens);
- Возможность динамической смены модели и подключения дополнительных провайдеров;
- Пример интеграции и автоматический fallback с Gemini через ProxyAPI.
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    OpenAIError,
    RateLimitError,
)

from config.settings import settings
from models.schemas import AIResponse, ChatMessage, MessageRole, TokenUsage
from utils.logger import get_logger

logger = get_logger(__name__)


class BaseAIProvider(ABC):
    """Абстрактный интерфейс LLM-провайдера для лёгкого расширения новыми моделями."""

    @abstractmethod
    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1500,
    ) -> AIResponse:
        """Выполняет асинхронный запрос к языковой модели и возвращает типизированный AIResponse."""


class OpenAIProvider(BaseAIProvider):
    """Основной провайдер для работы с OpenAI API (по умолчанию модель `gpt-4o-mini`)."""

    def __init__(
        self,
        api_key: str,
        default_model: str = "gpt-4o-mini",
        base_url: Optional[str] = None,
        timeout: float = 45.0,
    ) -> None:
        self.default_model = default_model
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
        )

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1500,
    ) -> AIResponse:
        target_model = model or self.default_model

        response = await self.client.chat.completions.create(
            model=target_model,
            messages=messages,  # type: ignore[arg-type]
            temperature=temperature,
            max_tokens=max_tokens,
        )

        content = (response.choices[0].message.content or "").strip()
        usage_obj = response.usage
        usage = TokenUsage(
            prompt_tokens=usage_obj.prompt_tokens if usage_obj else 0,
            completion_tokens=usage_obj.completion_tokens if usage_obj else 0,
            total_tokens=usage_obj.total_tokens if usage_obj else 0,
        )

        return AIResponse(
            content=content,
            model=response.model or target_model,
            usage=usage,
            used_fallback=False,
            provider="openai",
        )


class GeminiProxyProvider(BaseAIProvider):
    """
    Провайдер для работы с Google Gemini через ProxyAPI (OpenAI-совместимый шлюз).
    Endpoint по умолчанию: `https://api.proxyapi.ru/google/v1beta/openai/`
    """

    def __init__(
        self,
        api_key: str,
        default_model: str = "gemini-1.5-flash",
        base_url: str = "https://api.proxyapi.ru/google/v1beta/openai/",
        timeout: float = 45.0,
    ) -> None:
        self.default_model = default_model
        self.base_url = base_url
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
        )

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 1500,
    ) -> AIResponse:
        target_model = model or self.default_model

        response = await self.client.chat.completions.create(
            model=target_model,
            messages=messages,  # type: ignore[arg-type]
            temperature=temperature,
            max_tokens=max_tokens,
        )

        content = (response.choices[0].message.content or "").strip()
        usage_obj = response.usage
        usage = TokenUsage(
            prompt_tokens=usage_obj.prompt_tokens if usage_obj else 0,
            completion_tokens=usage_obj.completion_tokens if usage_obj else 0,
            total_tokens=usage_obj.total_tokens if usage_obj else 0,
        )

        return AIResponse(
            content=content,
            model=response.model or target_model,
            usage=usage,
            used_fallback=True,
            provider="gemini_proxyapi",
        )


class AIService:
    """
    Централизованный фасад работы с языковыми моделями.

    Отвечает за:
    1. Сборку контекстного окна (`role=system`, история до 100 сообщений, `role=user`);
    2. Вызов основной модели (`gpt-4o-mini` через OpenAI API);
    3. Подсчёт и логирование расхода токенов;
    4. Перехват сетевых/API ошибок и автоматический fallback (переключение между OpenAI и Gemini ProxyAPI
       или возврат дружелюбного сообщения об ошибке без падения бота).
    """

    AVAILABLE_MODELS: List[str] = [
        "gpt-4o-mini",
        "gpt-4o",
        "gemini-1.5-flash",
    ]

    def __init__(
        self,
        primary_provider: Optional[BaseAIProvider] = None,
        fallback_provider: Optional[BaseAIProvider] = None,
    ) -> None:
        self._current_model: str = settings.openai_model
        self.primary_provider: BaseAIProvider = primary_provider or OpenAIProvider(
            api_key=settings.openai_api_key,
            default_model=settings.openai_model,
            base_url=settings.openai_base_url,
            timeout=settings.ai_timeout_seconds,
        )

        # Если задан ключ GEMINI_API_KEY (или ProxyAPI ключ), инициализируем провайдер Gemini
        gemini_key = settings.gemini_api_key
        if fallback_provider is not None:
            self.fallback_provider: Optional[BaseAIProvider] = fallback_provider
        elif gemini_key:
            self.fallback_provider = GeminiProxyProvider(
                api_key=gemini_key,
                default_model=settings.gemini_model,
                base_url=settings.gemini_base_url,
                timeout=settings.ai_timeout_seconds,
            )
        else:
            self.fallback_provider = None

    @property
    def current_model(self) -> str:
        """Текущая модель по умолчанию."""
        return self._current_model

    def set_model(self, model_name: str) -> None:
        """Позволяет динамически сменить используемую LLM-модель."""
        self._current_model = model_name.strip()
        logger.info("Глобальная модель AIService изменена на: %s", self._current_model)

    @staticmethod
    def build_context_messages(
        system_prompt: str,
        history: List[ChatMessage],
        user_prompt: Optional[str] = None,
        max_history: int = 100,
    ) -> List[Dict[str, str]]:
        """
        Формирует контекстное окно для отправки в OpenAI API:
        1. `{"role": "system", "content": system_prompt}`
        2. Последние `max_history` (100) сообщений из истории активного диалога (`user` / `assistant`)
        3. Текущее сообщение пользователя `{"role": "user", "content": user_prompt}` (если не было добавлено заранее)
        """
        context: List[Dict[str, str]] = [
            {
                "role": MessageRole.SYSTEM.value,
                "content": system_prompt.strip(),
            }
        ]

        recent_messages = history[-max_history:] if max_history > 0 else []
        for msg in recent_messages:
            if msg.role in (
                MessageRole.USER.value,
                MessageRole.ASSISTANT.value,
                MessageRole.SYSTEM.value,
            ):
                context.append(msg.to_openai_dict())

        if user_prompt and user_prompt.strip():
            # Проверяем, не совпадает ли последнее сообщение в истории с текущим user_prompt
            if (
                not recent_messages
                or recent_messages[-1].role != MessageRole.USER.value
                or recent_messages[-1].content != user_prompt.strip()
            ):
                context.append(
                    {
                        "role": MessageRole.USER.value,
                        "content": user_prompt.strip(),
                    }
                )

        return context

    async def generate_response(
        self,
        system_prompt: str,
        history: List[ChatMessage],
        user_prompt: Optional[str] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> AIResponse:
        """
        Отправляет сформированный контекст в LLM, подсчитывает токены и обрабатывает
        ошибки сети, таймауты, лимиты API и fallback между моделями.
        """
        target_model = model or self._current_model
        temp = temperature if temperature is not None else settings.ai_temperature

        messages = self.build_context_messages(
            system_prompt=system_prompt,
            history=history,
            user_prompt=user_prompt,
            max_history=settings.max_history_messages,
        )

        # Определяем, запрашивается ли Gemini напрямую или OpenAI
        wants_gemini = target_model.lower().startswith("gemini")

        if wants_gemini and self.fallback_provider is not None:
            try:
                response = await self.fallback_provider.chat_completion(
                    messages=messages,
                    model=target_model,
                    temperature=temp,
                    max_tokens=settings.ai_max_tokens,
                )
                logger.info(
                    "Ответ от Gemini (%s) получен. Токены: prompt=%d, completion=%d, total=%d",
                    response.model,
                    response.usage.prompt_tokens,
                    response.usage.completion_tokens,
                    response.usage.total_tokens,
                )
                return response
            except Exception as gemini_exc:
                logger.warning(
                    "Ошибка при запросе к Gemini API (%s). Выполняем fallback на OpenAI (%s).",
                    gemini_exc,
                    settings.openai_model,
                )
                target_model = settings.openai_model

        # Основной запрос к OpenAI API (gpt-4o-mini)
        try:
            response = await self.primary_provider.chat_completion(
                messages=messages,
                model=target_model,
                temperature=temp,
                max_tokens=settings.ai_max_tokens,
            )
            logger.info(
                "Ответ от OpenAI (%s) получен. Токены: prompt=%d, completion=%d, total=%d",
                response.model,
                response.usage.prompt_tokens,
                response.usage.completion_tokens,
                response.usage.total_tokens,
            )
            return response

        except (APITimeoutError, APIConnectionError) as net_err:
            logger.error("Ошибка сети/таймаута при обращении к OpenAI API: %s", net_err)
            return await self._try_fallback_or_graceful_message(
                messages=messages,
                temperature=temp,
                user_friendly_reason=(
                    "⚠️ Превышено время ожидания или возникла ошибка сети при обращении к AI-серверу. "
                    "Пожалуйста, повторите запрос через несколько секунд."
                ),
            )

        except RateLimitError as rate_err:
            logger.error("Превышен лимит запросов (RateLimitError) OpenAI API: %s", rate_err)
            return await self._try_fallback_or_graceful_message(
                messages=messages,
                temperature=temp,
                user_friendly_reason=(
                    "⏳ Сейчас слишком много обращений к нейросети (превышен лимит скорости API). "
                    "Подождите 10–15 секунд и отправьте сообщение снова."
                ),
            )

        except (APIStatusError, OpenAIError) as api_err:
            logger.error("Ошибка API нейросети: %s", api_err)
            return await self._try_fallback_or_graceful_message(
                messages=messages,
                temperature=temp,
                user_friendly_reason=(
                    "⚠️ Сервис искусственного интеллекта временно вернул ошибку обработки запроса. "
                    "Попробуйте переформулировать сообщение или очистить историю в настройках."
                ),
            )

        except Exception as unexpected_err:
            logger.exception("Непредвиденная ошибка в AIService: %s", unexpected_err)
            return AIResponse(
                content=(
                    "⚠️ Произошла внутренняя ошибка при генерации ответа. "
                    "Мы уже записали её в журнал — пожалуйста, попробуйте ещё раз."
                ),
                model=target_model,
                usage=TokenUsage(),
                used_fallback=True,
                provider="fallback_local",
            )

    async def _try_fallback_or_graceful_message(
        self,
        messages: List[Dict[str, str]],
        temperature: float,
        user_friendly_reason: str,
    ) -> AIResponse:
        """
        Пытается выполнить резервный запрос через второй провайдер (если настроен),
        а при его отсутствии или ошибке возвращает вежливый fallback-ответ пользователю.
        """
        if self.fallback_provider is not None:
            try:
                logger.info("Запуск резервного провайдера (fallback)...")
                fallback_resp = await self.fallback_provider.chat_completion(
                    messages=messages,
                    model=settings.gemini_model,
                    temperature=temperature,
                    max_tokens=settings.ai_max_tokens,
                )
                return fallback_resp
            except Exception as fb_err:
                logger.error("Резервный провайдер также завершился ошибкой: %s", fb_err)

        return AIResponse(
            content=user_friendly_reason,
            model=self._current_model,
            usage=TokenUsage(),
            used_fallback=True,
            provider="fallback_local",
        )
