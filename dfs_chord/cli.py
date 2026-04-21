from __future__ import annotations

import argparse
import json
import shlex
from pathlib import Path

from .chord import ChordRing
from .dfs import DFS
from .paxos import PaxosGroup


def build_system(drop_rate: float = 0.0) -> DFS:
    chord = ChordRing(node_count=5, m_bits=16)
    paxos = PaxosGroup(replica_ids=["r1", "r2", "r3"], leader_id="r1", drop_rate=drop_rate)
    return DFS(chord=chord, paxos=paxos, page_size=1024, replica_count=3)


def run_demo() -> None:
    dfs = build_system(drop_rate=0.0)

    sample = Path("samples/input_records.csv")
    if not sample.exists():
        raise FileNotFoundError("samples/input_records.csv not found")

    dfs.touch("records.csv")
    dfs.append("records.csv", str(sample))
    result = dfs.sort_file("records.csv", "sorted_records.csv")

    print("=== TOPOLOGY ===")
    for row in dfs.chord.describe_topology():
        print(json.dumps(row))

    print("\n=== DFS FILES ===")
    print(dfs.ls())

    print("\n=== STAT sorted_records.csv ===")
    print(json.dumps(dfs.stat("sorted_records.csv"), indent=2))

    print("\n=== SORT RESULT ===")
    print(json.dumps(result, indent=2))

    print("\n=== HEAD sorted_records.csv (5) ===")
    print(dfs.head("sorted_records.csv", 5))

    print("\n=== PAXOS MESSAGE LOG (first 20) ===")
    for line in dfs.paxos.message_log[:20]:
        print(line)


def _run_one_command(dfs: DFS, tokens: list[str]) -> None:
    if not tokens:
        return

    cmd = tokens[0]
    if cmd == "help":
        print("Commands: touch <f>, append <f> <local_path>, read <f>, head <f> <n>, tail <f> <n>, ls, stat <f>, sort <in> <out>, delete <f>, topology, paxos, exit")
    elif cmd == "touch" and len(tokens) == 2:
        print(dfs.touch(tokens[1]))
    elif cmd == "append" and len(tokens) == 3:
        filename, local_path = tokens[1], tokens[2]
        if filename not in dfs.ls():
            dfs.touch(filename)
        print(dfs.append(filename, local_path))
    elif cmd == "read" and len(tokens) == 2:
        print(dfs.read(tokens[1]))
    elif cmd == "head" and len(tokens) == 3:
        print(dfs.head(tokens[1], int(tokens[2])))
    elif cmd == "tail" and len(tokens) == 3:
        print(dfs.tail(tokens[1], int(tokens[2])))
    elif cmd == "ls" and len(tokens) == 1:
        print(json.dumps(dfs.ls(), indent=2))
    elif cmd == "stat" and len(tokens) == 2:
        print(json.dumps(dfs.stat(tokens[1]), indent=2))
    elif cmd == "sort" and len(tokens) == 3:
        print(json.dumps(dfs.sort_file(tokens[1], tokens[2]), indent=2))
    elif cmd == "delete" and len(tokens) == 2:
        print(dfs.delete_file(tokens[1]))
    elif cmd == "topology" and len(tokens) == 1:
        print(json.dumps(dfs.chord.describe_topology(), indent=2))
    elif cmd == "paxos" and len(tokens) == 1:
        for msg in dfs.paxos.message_log:
            print(msg)
    else:
        print("Invalid command. Type 'help'.")


def run_shell() -> None:
    dfs = build_system(drop_rate=0.0)
    print("Stateful DFS shell started. Type 'help' for commands, 'exit' to quit.")
    while True:
        try:
            line = input("dfs> ").strip()
        except EOFError:
            print()
            break
        if not line:
            continue
        if line in {"exit", "quit"}:
            break
        try:
            tokens = shlex.split(line)
            _run_one_command(dfs, tokens)
        except Exception as exc:
            print(f"error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Chord + DFS + Simplified Paxos demo")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("demo", help="Run an end-to-end demo")
    sub.add_parser("shell", help="Run a stateful interactive DFS shell")

    p_touch = sub.add_parser("touch")
    p_touch.add_argument("filename")

    p_append = sub.add_parser("append")
    p_append.add_argument("filename")
    p_append.add_argument("local_path")

    p_read = sub.add_parser("read")
    p_read.add_argument("filename")

    p_sort = sub.add_parser("sort")
    p_sort.add_argument("input_filename")
    p_sort.add_argument("output_filename")

    args = parser.parse_args()
    dfs = build_system(drop_rate=0.0)

    if args.cmd == "demo":
        run_demo()
    elif args.cmd == "touch":
        print(dfs.touch(args.filename))
    elif args.cmd == "append":
        if args.filename not in dfs.ls():
            dfs.touch(args.filename)
        print(dfs.append(args.filename, args.local_path))
    elif args.cmd == "read":
        print(dfs.read(args.filename))
    elif args.cmd == "sort":
        print(json.dumps(dfs.sort_file(args.input_filename, args.output_filename), indent=2))
    elif args.cmd == "shell":
        run_shell()


if __name__ == "__main__":
    main()
