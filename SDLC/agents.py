"""The team's LLM agents: one LlmAgent per role, built per run (tools are bound to the workspace)."""

from __future__ import annotations

from dataclasses import dataclass

from google.adk.agents import LlmAgent
from google.genai import types

from SDLC import prompts
from SDLC.config import SdlcConfig
from SDLC.schemas import Check, CoderResult, DocsResult, Plan, Review, Spec, TestReport
from SDLC.workspace import Workspace


@dataclass
class Team:
    po: LlmAgent
    architect: LlmAgent
    coder: LlmAgent
    tester: LlmAgent
    reviewer: LlmAgent
    docs: LlmAgent
    control: LlmAgent


def _agent(name: str, model: str, template: str, cfg: SdlcConfig, schema, tools=(),
           temperature: float | None = None) -> LlmAgent:
    text = prompts.render(template, cfg)
    return LlmAgent(
        name=name,
        model=model,
        description=f"{name} of the issue-to-PR team",
        # A callable instruction is not templated by ADK (no {state} injection).
        instruction=lambda _ctx, _text=text: _text,
        output_schema=schema,
        tools=list(tools),
        # Context isolation: each role sees only the hand-off it is given,
        # not the other roles' conversations.
        include_contents="none",
        generate_content_config=(types.GenerateContentConfig(temperature=temperature)
                                 if temperature is not None else None),
    )


def build_team(cfg: SdlcConfig, ws: Workspace) -> Team:
    return Team(
        po=_agent("product_owner", cfg.model_strong, prompts.PO, cfg, Spec),
        architect=_agent("architect", cfg.model_strong, prompts.ARCHITECT, cfg, Plan,
                         ws.tools_for("architect")),
        coder=_agent("coder", cfg.model_strong, prompts.CODER, cfg, CoderResult, ws.tools_for("coder")),
        tester=_agent("tester", cfg.model_fast, prompts.TESTER, cfg, TestReport, ws.tools_for("tester")),
        # Lower temperature and (ideally) a different model for independent judgement.
        reviewer=_agent("reviewer", cfg.model_reviewer, prompts.REVIEWER, cfg, Review,
                        ws.tools_for("reviewer"), temperature=0.2),
        docs=_agent("docs_writer", cfg.model_fast, prompts.DOCS, cfg, DocsResult, ws.tools_for("docs")),
        control=_agent("control", cfg.model_fast, prompts.CONTROL, cfg, Check),
    )
