"""Command line entry point: ``python -m SDLC --repo owner/name --issue 42``.

Safe defaults: ``--writes none`` (nothing is sent to GitHub, see the outbox),
``--until plan`` (no code is written or executed) and ``--exec docker``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python -m SDLC", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--repo", help="GitHub repository owner/name")
    src.add_argument("--repo-path", type=Path, help="local folder or git repository (offline mode)")
    iss = p.add_mutually_exclusive_group(required=True)
    iss.add_argument("--issue", type=int, help="issue number (read from GitHub)")
    iss.add_argument("--issue-file", type=Path, help="issue as JSON file (see SDLC/examples/issues)")
    p.add_argument("--writes", choices=["none", "comments", "all"], default="none",
                   help="what may be written to GitHub (default: none → outbox only)")
    p.add_argument("--until", choices=["plan", "pr"], default="plan",
                   help="stop after the plan, or run until the pull request (default: plan)")
    p.add_argument("--exec", dest="exec_backend", choices=["docker", "local"], default="docker",
                   help="where tests/lint run (default: docker, without network)")
    p.add_argument("--i-trust-this-repo", action="store_true",
                   help="required with --exec local: repository code runs on this machine")
    p.add_argument("--trusted", default=os.getenv("SDLC_TRUSTED_MAINTAINERS", ""),
                   help="comma-separated GitHub logins allowed to set agent-ready")
    p.add_argument("--default-branch", help="default branch (GitHub: detected)")
    p.add_argument("--workdir", type=Path, help="work directory (default: .sdlc_work)")
    p.add_argument("--max-iterations", type=int, default=5)
    p.add_argument("--max-review-rounds", type=int, default=3)
    p.add_argument("--max-files", type=int, default=15)
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


async def run(args: argparse.Namespace) -> dict:
    from google.adk.apps.app import App
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    from SDLC.config import Budgets, ExecBackend, SdlcConfig, Until, Writes
    from SDLC.github import Gateway, GitHubApi, IssueFile
    from SDLC.workflow import build_workflow
    from SDLC.workspace import checkout

    token = os.getenv("GITHUB_TOKEN") or None
    repo = args.repo or f"local/{args.repo_path.resolve().name}"
    api = GitHubApi(args.repo, token) if args.repo else None
    reader = IssueFile(args.issue_file) if args.issue_file else api
    number = args.issue if args.issue is not None else reader.data.number

    cfg = SdlcConfig(
        repo=repo, issue_number=number,
        trusted_maintainers=[t.strip() for t in args.trusted.split(",") if t.strip()],
        writes=Writes(args.writes), until=Until(args.until), exec_backend=ExecBackend(args.exec_backend),
        budgets=Budgets(args.max_iterations, args.max_review_rounds, args.max_files),
    )
    if args.workdir:
        cfg.workdir = args.workdir
    if args.default_branch:
        cfg.default_branch = args.default_branch
    elif api:
        cfg.default_branch = api.default_branch()

    gateway = Gateway(cfg, reader, api, token)
    ws = checkout(cfg, str(args.repo_path) if args.repo_path else args.repo, token)
    logging.getLogger("sdlc").info("Workspace %s on branch %s (base %s)", ws.root, cfg.branch, ws.base[:8])

    app = App(name="sdlc", root_agent=build_workflow(cfg, gateway, ws))
    sessions = InMemorySessionService()
    session = await sessions.create_session(app_name="sdlc", user_id="sdlc")
    runner = Runner(app=app, session_service=sessions)
    msg = types.Content(role="user", parts=[types.Part(text=f"Work on issue #{number} of {repo}.")])

    result: dict = {}
    async for event in runner.run_async(user_id="sdlc", session_id=session.id, new_message=msg):
        author = getattr(event, "author", "") or ""
        out = getattr(event, "output", None)
        if isinstance(out, dict) and "outcome" in out:
            result = out
        elif event.content and event.content.parts and author not in ("user",):
            for part in event.content.parts:
                if part.function_call:
                    logging.getLogger("sdlc.events").info("%s → %s(%s)", author, part.function_call.name,
                                                          json.dumps(part.function_call.args)[:160])
    result["outbox"] = str(gateway.outbox.path)
    result["workspace"] = str(ws.root)
    return result


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    for noisy in ("httpx", "google_genai", "google.adk", "google_adk"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    if args.exec_backend == "local" and not args.i_trust_this_repo:
        print("--exec local runs repository code on this machine; add --i-trust-this-repo.", file=sys.stderr)
        return 2
    if args.writes != "none" and not args.repo:
        print("--writes comments|all needs --repo (GitHub).", file=sys.stderr)
        return 2
    if args.writes != "none" and not os.getenv("GITHUB_TOKEN"):
        print("--writes comments|all needs GITHUB_TOKEN in the environment.", file=sys.stderr)
        return 2
    if args.issue_file is None and not args.repo:
        print("--issue needs --repo; use --issue-file with --repo-path.", file=sys.stderr)
        return 2
    result = asyncio.run(run(args))
    print(json.dumps({k: result.get(k) for k in ("outcome", "summary", "pr_url", "outbox", "workspace")},
                     indent=2, ensure_ascii=False))
    return 0 if result.get("outcome") in ("pr_open", "plan_ready", "needs_info", "epic") else 1


if __name__ == "__main__":
    raise SystemExit(main())
