from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from opentelemetry import trace, propagate
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from openinference.instrumentation.langchain import LangChainInstrumentor

from langchain_anthropic import ChatAnthropic
from langchain_community.tools.tavily_search import TavilySearchResults
from langchain.agents import create_react_agent, AgentExecutor
from langchain_core.prompts import PromptTemplate

from telemetry import setup_telemetry
import config


@asynccontextmanager
async def lifespan(app: FastAPI):
    provider = setup_telemetry("research-service")
    LangChainInstrumentor().instrument(tracer_provider=provider)
    yield


app = FastAPI(lifespan=lifespan)
FastAPIInstrumentor.instrument_app(app)


@app.post("/research")
async def research(request: Request, body: dict):
    topic = body.get("topic", "")

    # Continue the trace from the orchestrator
    context = propagate.extract(dict(request.headers))
    tracer = trace.get_tracer("research-service")

    with tracer.start_as_current_span("agent1.research", context=context) as span:
        span.set_attribute("agent.framework", "langchain")
        span.set_attribute("agent.model", "claude-sonnet-4-5")
        span.set_attribute("agent.name", "researcher")
        span.set_attribute("pipeline.topic", topic)

        brief = _run_research_agent(topic)

        span.set_attribute("output.length", len(brief))
        span.set_attribute("output.preview", brief[:200])

    return {"brief": brief}


def _run_research_agent(topic: str) -> str:
    llm = ChatAnthropic(
        model="claude-sonnet-4-5",
        api_key=config.ANTHROPIC_API_KEY,
        temperature=0.3
    )

    search_tool = TavilySearchResults(
        max_results=5,
        api_key=config.TAVILY_API_KEY
    )
    tools = [search_tool]

    prompt = PromptTemplate.from_template("""
You are an expert research assistant.
Use the search tool to gather current, accurate information, then
produce a structured research brief.

The brief must contain:
- 5 key facts or statistics
- 3 main angles or perspectives to explore
- A suggested outline: intro, 3 body sections, conclusion
- 3 credible sources with URLs

Topic: {input}

You have access to the following tools:
{tools}

Tool names: {tool_names}

Use this exact format:
Thought: what do I need to search for?
Action: tool name
Action Input: search query
Observation: tool result
... (repeat Thought/Action/Observation as needed)
Thought: I have enough information to write the brief
Final Answer: the complete structured research brief

{agent_scratchpad}
""")

    agent = create_react_agent(llm=llm, tools=tools, prompt=prompt)
    executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=False,
        max_iterations=6,
        handle_parsing_errors=True
    )

    result = executor.invoke({"input": topic})
    return result["output"]


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
