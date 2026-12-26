import subprocess
import sys
from pathlib import Path


def bundled_cli() -> Path:
    import claude_agent_sdk  # noqa: PLC0415 - only needed for the one-time sign-in

    return Path(claude_agent_sdk.__file__).parent / "_bundled" / "claude"


def main() -> int:
    """One-time sign-in with the owner's Claude plan (or `status`); kept in CLAUDE_CONFIG_DIR."""
    action = "status" if sys.argv[1:] == ["status"] else "login"
    return subprocess.call([str(bundled_cli()), "auth", action])  # noqa: S603


if __name__ == "__main__":
    raise SystemExit(main())
