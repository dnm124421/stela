"""STELA launchable CLI, interactive shell, and local API runner."""

from __future__ import annotations

import argparse
import json
import sys

import uvicorn

from stela import __version__
from stela.api.server import create_app
from stela.config import load_config
from stela.cortex.engine import StelaEngine


def _print_shell_banner(engine: StelaEngine) -> None:
    print(f"STELA v{__version__} — Autonomous Personal Intelligence Foundation")
    print(f"Data directory: {engine.config.data_folder}")
    print(f"Autonomy: {engine.config.modes.autonomy.value} | Discipline: {engine.config.modes.discipline.value} | Spend limit: {engine.config.budget.currency} {engine.config.budget.additional_spending_limit:.0f}")
    print("Commands: status | daily plan | remember: <key> = <val> | correct: <key> = <val> | recall <query>")
    print("          open <app> | stela, awaken [nova|tide|ember|frost|verdant|volt|eclipse|celestial] | stela, next eye | stela, rest | emergency stop | exit")


def cli_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="stela", description="STELA Personal Intelligence System")
    parser.add_argument("--version", action="version", version=f"STELA {__version__}")
    sub = parser.add_subparsers(dest="subcommand", required=False)

    run_p = sub.add_parser("run", help="Execute a single STELA command end-to-end")
    run_p.add_argument("command", nargs="+", help="Command text")

    sub.add_parser("status", help="Inspect STELA runtime, hardware, connectors, and budget")
    sub.add_parser("shell", help="Start interactive STELA command REPL")

    serve_p = sub.add_parser("serve", help="Start local authenticated FastAPI IPC server")
    serve_p.add_argument("--port", type=int, default=None)

    args = parser.parse_args(argv)
    subcmd = args.subcommand or "shell"
    cfg = load_config()
    engine = StelaEngine(cfg)

    try:
        if subcmd == "status":
            res = engine.execute_command("status", trigger="cli_status")
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0 if res.get("ok") else 1

        if subcmd == "run":
            cmd_text = " ".join(args.command)
            res = engine.execute_command(cmd_text, trigger="cli_run")
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0 if res.get("ok") else 1

        if subcmd == "shell":
            _print_shell_banner(engine)
            while True:
                try:
                    line = input("stela> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                if not line:
                    continue
                if line.lower() in {"exit", "quit"}:
                    break
                if line.lower() == "help":
                    _print_shell_banner(engine)
                    continue
                res = engine.execute_command(line, trigger="cli_shell")
                print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0

        if subcmd == "serve":
            app, token = create_app(engine=engine)
            port = args.port or cfg.server.port
            print(f"STELA IPC listening on http://{cfg.server.host}:{port}")
            print(f"Session Bearer Token: {token}")
            uvicorn.run(app, host=cfg.server.host, port=port, log_level="warning")
            return 0
    finally:
        engine.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(cli_main(sys.argv[1:]))
