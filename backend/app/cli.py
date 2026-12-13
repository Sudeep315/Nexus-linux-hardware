"""NEXUS Terminal CLI for Linux hardware inspection and conversational Q&A."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

# Ensure backend/ is importable when invoked directly
_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.agents.orchestrator import HardwareAssistantOrchestrator  # noqa: E402
from app.hardware.aggregator import get_hardware_summary  # noqa: E402
from app.hardware.capabilities import detect_capabilities  # noqa: E402
from app.tools.registry import ToolRegistry  # noqa: E402

console = Console()


def cmd_inspect(as_json: bool) -> None:
    summary = get_hardware_summary(refresh=True)
    if as_json:
        print(json.dumps(summary.model_dump(), indent=2))
        return
    table = Table(title="NEXUS Hardware Inventory", show_header=True)
    table.add_column("Subsystem", style="cyan", no_wrap=True)
    table.add_column("Verified Summary")
    table.add_column("Source", style="dim")

    table.add_row(
        "OS & Kernel",
        f"{summary.os.distribution or summary.os.os_family} ({summary.os.kernel_release}) [{summary.os.architecture}]",
        summary.os.metadata.source or "-",
    )
    table.add_row(
        "CPU",
        f"{summary.cpu.model or 'Unknown'} | {summary.cpu.physical_cores}C/{summary.cpu.logical_processors}T",
        summary.cpu.metadata.source or "-",
    )
    table.add_row(
        "Memory",
        f"Installed={summary.memory.installed_gb or '?'} GB | Usable={summary.memory.usable_os_gb or '?'} GB | Avail={summary.memory.available_gb or '?'} GB",
        summary.memory.metadata.source or "-",
    )
    table.add_row(
        "Storage",
        f"{len(summary.storage.devices)} device(s) | NVMe={summary.storage.nvme_count}, SATA SSD={summary.storage.sata_ssd_count}, HDD={summary.storage.hdd_count}",
        summary.storage.metadata.source or "-",
    )
    table.add_row(
        "GPU",
        ", ".join(f"{g.model} ({g.classification})" for g in summary.gpu.gpus) or "Unavailable",
        summary.gpu.metadata.source or "-",
    )
    table.add_row(
        "Thermals",
        f"Max {summary.temperature.max_temp_c}°C ({summary.temperature.overheating_risk})" if summary.temperature.max_temp_c is not None else "Unavailable",
        summary.temperature.metadata.source or "-",
    )
    console.print(table)


def cmd_capabilities() -> None:
    caps = detect_capabilities()
    console.print_json(data=caps.model_dump())


async def cmd_ask(question: str, conv_id: str | None = None) -> str:
    orch = HardwareAssistantOrchestrator()
    resp = await orch.handle_message(message=question, conversation_id=conv_id)
    console.print(Panel(Markdown(resp.answer), title=f"NEXUS [{resp.model_used}]", subtitle=f"Tools: {', '.join(resp.tools_invoked) or 'cached'}"))
    return resp.conversation_id


async def cmd_chat() -> None:
    console.print(Panel("NEXUS Interactive Hardware Assistant CLI — type `exit` to quit.", style="bold cyan"))
    conv_id: str | None = None
    while True:
        try:
            q = console.input("[bold green]you>[/bold green] ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            continue
        if q.lower() in ("exit", "quit", ":q"):
            break
        conv_id = await cmd_ask(q, conv_id=conv_id)


def main() -> None:
    parser = argparse.ArgumentParser(prog="nexus", description="NEXUS Linux Hardware Intelligence CLI")
    sub = parser.add_subparsers(dest="command")

    p_insp = sub.add_parser("inspect", help="Inspect full hardware summary")
    p_insp.add_argument("--json", action="store_true", help="Output raw JSON")

    sub.add_parser("capabilities", help="Show Linux tool/interface availability")
    sub.add_parser("tools", help="List strict allowlisted tools")

    p_ask = sub.add_parser("ask", help="Ask a single hardware question")
    p_ask.add_argument("question", type=str, help="Natural language question")

    sub.add_parser("chat", help="Start interactive multi-turn CLI assistant")

    args = parser.parse_args()
    if args.command == "inspect":
        cmd_inspect(as_json=args.json)
    elif args.command == "capabilities":
        cmd_capabilities()
    elif args.command == "tools":
        for spec in ToolRegistry().list_specs():
            console.print(f"- [cyan]{spec.name}[/cyan] ({spec.permission_level}): {spec.description}")
    elif args.command == "ask":
        asyncio.run(cmd_ask(args.question))
    elif args.command == "chat":
        asyncio.run(cmd_chat())
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
