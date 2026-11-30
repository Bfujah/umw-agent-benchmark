"""
LLM provider abstraction.

This module defines the interface that the LLM Orchestrator uses to talk to a
language model, plus a concrete AnthropicProvider implementation. The
abstraction is intentionally narrow — three operations:

  1. send a message (system prompt + user message + optional tool definitions)
     and get back either a final text response or a tool-use request
  2. continue a conversation (append a tool result, get next response)
  3. report current model + provider so the orchestrator can log it

Adding an OpenAIProvider later is a matter of implementing the same interface
against OpenAI's chat-completions API. The orchestrator never touches a
provider-specific type.

Why this split: keeping provider-specific code in one module means the
orchestrator's logic (Pattern A + C, multi-turn conversation) stays
testable with a mock provider that doesn't need an API key.
"""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


logger = logging.getLogger("umw_agentic.llm_provider")


# ============================================================
# DATA TYPES — provider-agnostic
# ============================================================

@dataclass
class ToolDefinition:
    """
    Provider-agnostic tool description. Each provider's adapter translates
    this into the right schema (Anthropic uses {name, description, input_schema}).
    """
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolCall:
    """
    Represents an LLM's request to invoke one tool. The orchestrator runs the
    Python function for `name` with `arguments` and returns a ToolResult.
    """
    id: str           # provider-assigned identifier; needed to correlate result with call
    name: str
    arguments: dict[str, Any]


@dataclass
class ToolResult:
    """The orchestrator's response to one ToolCall. Sent back to the LLM."""
    call_id: str
    content: str      # serialized result, typically JSON
    is_error: bool = False


@dataclass
class LLMResponse:
    """
    Provider-agnostic response. Either contains final text (model is done),
    or one-or-more tool calls (model wants to invoke tools and continue), or
    both (model produced some text and also wants tools).
    """
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = ""           # 'end_turn', 'tool_use', 'max_tokens', ...
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def wants_tools(self) -> bool:
        return len(self.tool_calls) > 0


# ============================================================
# PROVIDER INTERFACE
# ============================================================

class LLMProvider(ABC):
    """
    Interface for a language model provider.

    The orchestrator constructs one of these once per conversation and calls
    `send()` to drive the multi-turn tool-use loop. Implementations must be
    thread-safe for single-conversation use; multiple concurrent conversations
    should each construct their own provider instance.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name for logging/reporting (e.g. 'anthropic', 'openai')."""

    @property
    @abstractmethod
    def model(self) -> str:
        """Current model identifier (e.g. 'claude-haiku-4-5')."""

    @abstractmethod
    async def send(self,
                    system: str,
                    messages: list[dict[str, Any]],
                    tools: list[ToolDefinition] | None = None,
                    max_tokens: int = 2048) -> LLMResponse:
        """
        Send a conversation turn and return the response.

        Args:
            system:    System prompt
            messages:  Conversation history in provider-neutral format. Each entry
                       is {'role': 'user'|'assistant', 'content': str|list}.
                       Lists are used for messages containing tool calls/results.
            tools:     Available tools the LLM may invoke
            max_tokens: Token budget for the response

        Returns LLMResponse with either final text or tool-use requests.
        """


# ============================================================
# ANTHROPIC IMPLEMENTATION
# ============================================================

class AnthropicProvider(LLMProvider):
    """
    Provider for Anthropic's Claude family via the messages API.

    Reads ANTHROPIC_API_KEY from the environment. Uses the async client so
    it composes naturally with the framework's async-first design.
    """

    def __init__(self,
                  model: str = "claude-haiku-4-5",
                  api_key: str | None = None):
        try:
            from anthropic import AsyncAnthropic
        except ImportError as e:
            raise ImportError(
                "The Anthropic SDK is required for the LLM Orchestrator. "
                "Install with: pip install -e \".[llm]\""
            ) from e

        api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError(
                "No Anthropic API key. Set the ANTHROPIC_API_KEY environment "
                "variable or pass api_key= explicitly. Get a key from "
                "https://console.anthropic.com/."
            )

        self._client = AsyncAnthropic(api_key=api_key)
        self._model = model

    @property
    def name(self) -> str:
        return "anthropic"

    @property
    def model(self) -> str:
        return self._model

    async def send(self,
                    system: str,
                    messages: list[dict[str, Any]],
                    tools: list[ToolDefinition] | None = None,
                    max_tokens: int = 2048) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.input_schema,
                }
                for t in tools
            ]

        response = await self._client.messages.create(**kwargs)

        # Parse the response: text blocks and tool_use blocks
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(ToolCall(
                    id=block.id,
                    name=block.name,
                    arguments=dict(block.input) if block.input else {},
                ))

        return LLMResponse(
            text="\n".join(text_parts),
            tool_calls=tool_calls,
            stop_reason=response.stop_reason or "",
            raw={"id": response.id, "model": response.model,
                 "usage": dict(response.usage) if response.usage else {}},
        )


# ============================================================
# MOCK PROVIDER — for tests
# ============================================================

class MockLLMProvider(LLMProvider):
    """
    Mock provider for tests. Returns scripted responses from a queue.

    Each call to send() pops the next scripted LLMResponse from `responses`.
    If the queue is empty, returns a default "no more responses scripted"
    response so tests fail predictably rather than hanging.
    """

    def __init__(self, responses: list[LLMResponse] | None = None,
                  model: str = "mock-model-1"):
        self.responses = list(responses) if responses else []
        self.call_log: list[dict[str, Any]] = []
        self._model = model

    @property
    def name(self) -> str:
        return "mock"

    @property
    def model(self) -> str:
        return self._model

    async def send(self, system, messages, tools=None, max_tokens=2048):
        self.call_log.append({
            "system": system,
            "messages": list(messages),
            "tools": [t.name for t in tools] if tools else [],
        })
        if not self.responses:
            return LLMResponse(
                text="(mock: no more responses scripted)",
                stop_reason="end_turn",
            )
        return self.responses.pop(0)
