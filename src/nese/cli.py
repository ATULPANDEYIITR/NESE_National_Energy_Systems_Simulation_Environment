"""Command-line interface for NESE scenarios."""
from __future__ import annotations
import argparse
import json
import sys
from importlib.resources import files
from pathlib import Path
from typing import Sequence
from .engine import simulate
from .errors import ScenarioError
from .jsonutil import loads_strict
from .models import Scenario
from .reporting import format_summary,to_csv,to_json

def _load_scenario(path:Path)->Scenario:
    try: raw=loads_strict(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ScenarioError(f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    except OSError as exc: raise ScenarioError(f"cannot read {path}: {exc}") from exc
    return Scenario.from_mapping(raw)

def _demo_scenario()->Scenario:
    content=files("nese").joinpath("data").joinpath("base_case.json").read_text(encoding="utf-8")
    return Scenario.from_mapping(loads_strict(content))

def _parser()->argparse.ArgumentParser:
    parser=argparse.ArgumentParser(prog="nese",description="Scenario-driven hourly electricity-system simulator.")
    sub=parser.add_subparsers(dest="command",required=True)
    validate=sub.add_parser("validate",help="validate a JSON scenario"); validate.add_argument("scenario",type=Path)
    sim=sub.add_parser("simulate",help="simulate a JSON scenario"); sim.add_argument("scenario",type=Path); _add_output_options(sim)
    demo=sub.add_parser("demo",help="run the bundled 24-hour example"); _add_output_options(demo)
    web=sub.add_parser("serve",help="start the browser dashboard")
    web.add_argument("--host",default="127.0.0.1",help="bind address (default: localhost)")
    web.add_argument("--port",type=int,default=8765,help="TCP port (default: 8765)")
    web.add_argument("--database",type=Path,help="SQLite database path (overrides NESE_DATABASE_PATH)")
    backup=sub.add_parser("backup",help="create a consistent SQLite database backup")
    backup.add_argument("--output",type=Path,required=True,help="backup file destination")
    backup.add_argument("--database",type=Path,help="active SQLite database path")
    return parser

def _add_output_options(parser:argparse.ArgumentParser)->None:
    parser.add_argument("--format",choices=("summary","json","csv"),default="summary",help="output format")
    parser.add_argument("--output",type=Path,help="write output to a file instead of stdout")

def _emit(content:str,output:Path|None)->None:
    if output is None: sys.stdout.write(content); return
    try:
        output.parent.mkdir(parents=True,exist_ok=True); output.write_text(content,encoding="utf-8")
    except OSError as exc: raise ScenarioError(f"cannot write {output}: {exc}") from exc
    print(f"Wrote {output}")

def main(argv:Sequence[str]|None=None)->int:
    args=_parser().parse_args(argv)
    try:
        if args.command=="serve":
            from .web import serve
            serve(args.host,args.port,str(args.database) if args.database else None); return 0
        if args.command=="backup":
            from .storage import SQLiteStore
            store=SQLiteStore(args.database)
            print(f"Database backup created: {store.backup(args.output)}"); return 0
        if args.command=="validate":
            scenario=_load_scenario(args.scenario)
            print(f"Valid scenario: {scenario.name} ({len(scenario.hours)} intervals, {len(scenario.generators)} generators)")
            return 0
        scenario=_demo_scenario() if args.command=="demo" else _load_scenario(args.scenario)
        result=simulate(scenario)
        renderer={"summary":format_summary,"json":to_json,"csv":to_csv}
        _emit(renderer[args.format](result),args.output); return 0
    except (ScenarioError,OSError,ValueError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2

if __name__=="__main__": raise SystemExit(main())
