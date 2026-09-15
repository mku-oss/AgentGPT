from typing import Any

from fastapi.responses import StreamingResponse as FastAPIStreamingResponse
from lanarky.responses import StreamingResponse
from langchain import LLMChain

from reworkd_platform.web.api.agent.atomic_reasoning import observed_input_for_task
from reworkd_platform.web.api.agent.tools.tool import Tool


class Reason(Tool):
    description = (
        "Reason about a task from existing information using Atomic Reasoning. "
        "Deconstruct provided facts, state unknowns, and produce non-destructive next steps. "
        "Use this when search is unnecessary or when analyzing supplied HTTP, JSON, or source excerpts."
    )
    public_description = (
        "Analyze provided facts with Atomic Reasoning. Does not invent missing fields."
    )
    arg_description = (
        "Optional facts to analyze: HTTP requests, JSON, source excerpts, or notes. "
        "Only fields present in this argument and the task are valid evidence."
    )

    async def call(
        self, goal: str, task: str, input_str: str, *args: Any, **kwargs: Any
    ) -> FastAPIStreamingResponse:
        from reworkd_platform.web.api.agent.prompts import atomic_reasoning_prompt

        chain = LLMChain(llm=self.model, prompt=atomic_reasoning_prompt)
        observed_input = observed_input_for_task(task, input_str)

        return StreamingResponse.from_chain(
            chain,
            {
                "goal": goal,
                "language": self.language,
                "task": task,
                "observed_input": observed_input,
            },
            media_type="text/event-stream",
        )
