from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from opentelemetry import trace, propagate
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from openinference.instrumentation.crewai import CrewAIInstrumentor

from crewai import Agent, Task, Crew, LLM

from telemetry import setup_telemetry
import config


@asynccontextmanager
async def lifespan(app: FastAPI):
    provider = setup_telemetry("writer-service")
    CrewAIInstrumentor().instrument(tracer_provider=provider)
    yield


app = FastAPI(lifespan=lifespan)
FastAPIInstrumentor.instrument_app(app)


@app.post("/write")
async def write(request: Request, body: dict):
    topic = body.get("topic", "")
    research_brief = body.get("brief", "")

    # Continue the trace from the orchestrator
    context = propagate.extract(dict(request.headers))
    tracer = trace.get_tracer("writer-service")

    with tracer.start_as_current_span("agent2.writing", context=context) as span:
        span.set_attribute("agent.framework", "crewai")
        span.set_attribute("agent.model", "deepseek-chat")
        span.set_attribute("agent.name", "writer")
        span.set_attribute("input.brief_length", len(research_brief))

        post = _run_writing_agent(topic, research_brief)

        span.set_attribute("output.length", len(post))

    return {"post": post}


def _run_writing_agent(topic: str, research_brief: str) -> str:
    llm = LLM(
        model="deepseek/deepseek-chat",
        api_key=config.DEEPSEEK_API_KEY,
        base_url="https://api.deepseek.com"
    )

    writer = Agent(
        role="Blog Writer",
        goal="Write an engaging, well-structured blog post from a research brief",
        backstory="""You are a professional content writer with a talent for
        turning dense research into readable, compelling blog posts that
        people actually want to read.""",
        llm=llm,
        verbose=False
    )

    writing_task = Task(
        description=f"""
        Write a complete blog post on the topic: "{topic}"

        Use the following research brief as your only source material.
        Do not invent facts not present in the brief.

        Research brief:
        {research_brief}

        Requirements:
        - A compelling title
        - A short introduction that hooks the reader
        - 3 body sections matching the brief's suggested outline
        - A concrete conclusion with a call to action
        - 600 to 800 words total
        - Conversational but authoritative tone
        """,
        expected_output="A complete blog post with title, sections, and conclusion",
        agent=writer
    )

    crew = Crew(agents=[writer], tasks=[writing_task], verbose=False)
    result = crew.kickoff()
    return str(result)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
