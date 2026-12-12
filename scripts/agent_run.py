"""Private operator CLI for optional MCP and live advisory execution."""
import argparse
import asyncio
import os
from pathlib import Path
import sys
from citymind.api.schemas import PM25Measurement
from citymind.agents.profiles import run


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["mcp", "groq"])
    parser.add_argument("--value", type=float, required=True)
    parser.add_argument("--measured-at", required=True)
    args = parser.parse_args()
    try:
        sample = PM25Measurement(value=args.value, measured_at=args.measured_at)
        if args.profile == "groq":
            # Use the same authenticated operator endpoint and review ledger as the dashboard.
            launcher = str(Path(__file__).with_name("workspace.py"))
            os.execv(sys.executable, [sys.executable, "-B", launcher, "investigate", "--profile", "groq",
                                      "--value", str(sample.value), "--measured-at", sample.measured_at.isoformat()])
        print(asyncio.run(run(args.profile, sample)))
    except Exception:
        raise SystemExit("Investigation unavailable. Check authorization, local assets and runtime limits.") from None
