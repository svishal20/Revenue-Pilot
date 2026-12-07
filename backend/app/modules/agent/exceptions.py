"""
Exceptions for the Merchant Growth Agent. Every one of these is caught
somewhere in the tool-call loop (app/modules/agent/service.py) and
turned into either a structured tool-result the LLM can react to, or a
graceful fallback response to the client -- none of these should ever
surface as an unhandled 500.
"""


class AgentError(Exception):
    """Base class for all agent-related errors."""


# --- Tool errors (caught per tool-call, turned into a tool result the
# LLM sees, never raised out of the loop) ---

class UnknownToolError(AgentError):
    def __init__(self, tool_name: str):
        self.tool_name = tool_name
        super().__init__(f"Unknown tool: {tool_name}")


class InvalidToolArgumentsError(AgentError):
    def __init__(self, tool_name: str, detail: str):
        self.tool_name = tool_name
        self.detail = detail
        super().__init__(f"Invalid arguments for tool {tool_name}: {detail}")


class ToolExecutionError(AgentError):
    def __init__(self, tool_name: str, detail: str):
        self.tool_name = tool_name
        self.detail = detail
        super().__init__(f"Tool {tool_name} failed: {detail}")


# --- LLM provider errors (caught at the service loop level, turned
# into a graceful fallback ChatResult, never a 500) ---

class LLMError(AgentError):
    """Base class for LLM-provider-level failures."""


class LLMUnavailableError(LLMError):
    """No API key configured, or the provider could not be reached at all."""


class LLMTimeoutError(LLMError):
    pass


class LLMRateLimitError(LLMError):
    pass


class MaxIterationsExceededError(AgentError):
    """The tool-call loop hit its iteration cap without reaching a final answer."""
