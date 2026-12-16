"""Deploy the summary critic as a Docker Space on Hugging Face.

    export HF_TOKEN=hf_...  GOOGLE_API_KEY=...
    uv run --with huggingface_hub python external_agents/summary_critic/deploy_hf.py --space user/summary-critic

Secrets are stored as Space secrets (never in the uploaded files).
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

from huggingface_hub import HfApi

HERE = Path(__file__).resolve().parent
FILES = ["README.md", "Dockerfile", "requirements.txt", "critic_agent.py", ".dockerignore"]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--space", required=True, help="<hf-user>/<space-name>")
    p.add_argument("--private", action="store_true", help="private Space (callers then also need an HF token)")
    p.add_argument("--a2a-key", default=os.getenv("A2A_API_KEY"), help="shared secret (default: generated)")
    p.add_argument("--model", default=os.getenv("CRITIC_MODEL", "gemini-3.5-flash"))
    args = p.parse_args()

    token, gkey = os.getenv("HF_TOKEN"), os.getenv("GOOGLE_API_KEY")
    if not token or not gkey:
        print("Set HF_TOKEN and GOOGLE_API_KEY in the environment.", file=sys.stderr)
        return 2
    a2a_key = args.a2a_key or secrets.token_urlsafe(32)

    api = HfApi(token=token)
    api.create_repo(args.space, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True)
    api.add_space_secret(args.space, "GOOGLE_API_KEY", gkey)
    api.add_space_secret(args.space, "A2A_API_KEY", a2a_key)
    api.add_space_variable(args.space, "GOOGLE_GENAI_USE_VERTEXAI", "FALSE")
    api.add_space_variable(args.space, "CRITIC_MODEL", args.model)
    api.upload_folder(repo_id=args.space, repo_type="space", folder_path=HERE, allow_patterns=FILES,
                      commit_message="Deploy summary critic (A2A)")

    # Space URL: https://<user>-<name>.hf.space ('_' and '.' become '-').
    host = "https://" + args.space.replace("/", "-").replace("_", "-").replace(".", "-").lower() + ".hf.space"
    print(f"Deployed: https://huggingface.co/spaces/{args.space} (build takes a few minutes)")
    print("Add to the app's .env:")
    print(f"SUMMARY_CRITIC_URL={host}")
    print(f"SUMMARY_CRITIC_API_KEY={a2a_key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
