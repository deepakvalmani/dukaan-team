"""Copy the agent modules the Vercel app needs from the repo root into vercel-app/.

Vercel bundles only the vercel-app/ folder, so these files are duplicated there.
Run after changing any of them at the root:  python scripts/sync_vercel_app.py
"""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "vercel-app"
FILES = ["agents.py", "store.py", "customer_agent.py", "agent_strings.py",
         "prompts/customer_agent.md", "demo/menu.json"]

if __name__ == "__main__":
    for rel in FILES:
        src, dst = ROOT / rel, APP / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        print(f"copied {rel}")
