"""Owner-only entry point after separate account, rights and egress approval."""
import argparse
import getpass
import os
import sys
import warnings

if __package__:
    from scripts.workspace import ROOT, private_environment
else:
    from workspace import ROOT, private_environment


def session(scope, cycles):
    """Build the minimal child environment before prompting for its one secret."""
    env = private_environment()
    env["PYTHONPATH"] = str(ROOT / "src")
    if type(cycles) is not int or not 1 <= cycles <= 4 or (scope != "refresh" and cycles != 1):
        raise ValueError("Only refresh accepts a cycle count")
    if scope in ("initial", "refresh"):
        env["CITYMIND_OPENAQ_PROFILE"] = ("approved-free-izmir-hourly" if scope == "initial"
                                         else "approved-free-izmir-refresh")
        env.update(CITYMIND_OPENAQ_CYCLES=str(cycles), CITYMIND_OPENAQ_HOURS="24")
        for field in ("PROVIDER", "LICENSE", "LATITUDE", "LONGITUDE"):
            value = input(f"Approved OpenAQ {field.lower()} for station 2946 (numeric) > ").strip()
            env["CITYMIND_OPENAQ_" + field] = value
        return env, "OPENAQ_API_KEY", ["-m", "citymind.ingestion.snapshot"]
    if scope in ("smoke", "smoke-recovery"):
        env.update(CITYMIND_GROQ_SMOKE="approved-free-synthetic-once", CITYMIND_TEXT_RAIL="nemo",
                   LLM_PROVIDER="groq", LLM_ENABLED="true", LLM_MODEL="openai/gpt-oss-120b",
                   LLM_MAX_OUTPUT_TOKENS="256", LLM_TIMEOUT_SECONDS="15", CITYMIND_MAX_RUNTIME_SECONDS="15",
                   CITYMIND_MAX_LLM_CALLS="1", CITYMIND_MAX_TOTAL_TOKENS="6000", CITYMIND_MAX_RETRIES="0")
        if scope == "smoke-recovery":
            del env["CITYMIND_GROQ_SMOKE"]
            env["CITYMIND_GROQ_RECOVERY"] = "approved-free-synthetic-recovery-v2"
            return env, "GROQ_API_KEY", ["-m", "citymind.llm.smoke_recovery"]
        return env, "GROQ_API_KEY", ["scripts/groq_smoke.py"]
    if scope in ("authorize-retrospective", "retrospective"):
        env.update(CITYMIND_TEXT_RAIL="nemo", LLM_PROVIDER="groq", LLM_ENABLED="true",
                   LLM_MODEL="openai/gpt-oss-120b", LLM_MAX_OUTPUT_TOKENS="256",
                   LLM_TIMEOUT_SECONDS="15", CITYMIND_MAX_RUNTIME_SECONDS="30",
                   CITYMIND_MAX_LLM_CALLS="1", CITYMIND_MAX_TOTAL_TOKENS="6000",
                   CITYMIND_MAX_RETRIES="0")
        command = ["-m", "citymind.agents.groq_retrospective"]
        if scope == "authorize-retrospective":
            command.append("--authorize")
        else:
            env["CITYMIND_GROQ_RETROSPECTIVE_ONCE"] = "approved-free-izmir-retrospective-once"
        return env, "GROQ_API_KEY", command
    if scope == "advisory":
        env["CITYMIND_GROQ_ONCE"] = "approved-free-snapshot-once"
        return env, "GROQ_API_KEY", ["scripts/workspace.py", "start", "--local-ai",
                                    str(ROOT / ".local-reports/final"), "--groq-once"]
    raise ValueError("Unknown provider scope")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=("initial", "refresh", "smoke", "smoke-recovery", "advisory",
                                          "authorize-retrospective", "retrospective"))
    parser.add_argument("--cycles", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--owner-approved-free", action="store_true", required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty() or os.getenv("CITYMIND_OFFLINE_DEMO") == "1":
        parser.error("Use a private interactive terminal outside Demo")
    os.umask(0o077)
    os.chdir(ROOT)
    warnings.simplefilter("error", getpass.GetPassWarning)
    try:
        env, key, command = session(args.scope, args.cycles)
        env[key] = getpass.getpass(f"{key} (hidden) > ")
        if not env[key]:
            raise ValueError("Empty credential")
        os.execve(sys.executable, [sys.executable, "-B", *command], env)
    except (ValueError, EOFError, OSError, getpass.GetPassWarning):
        raise SystemExit("Private session blocked. Check the terminal, scope and configuration.") from None


if __name__ == "__main__":
    main()
