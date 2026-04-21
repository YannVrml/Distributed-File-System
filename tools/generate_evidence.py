from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dfs_chord.cli import build_system
from tools.validate_sorted import validate


def main() -> None:
    evidence_dir = Path("evidence")
    evidence_dir.mkdir(parents=True, exist_ok=True)

    dfs = build_system(drop_rate=0.0)

    sample = Path("samples/input_records.csv")
    if not sample.exists():
        raise FileNotFoundError("samples/input_records.csv not found")

    dfs.touch("records.csv")
    dfs.append("records.csv", str(sample))
    sort_stats = dfs.sort_file("records.csv", "sorted_records.csv")

    sorted_text = dfs.read("sorted_records.csv")
    sorted_file = evidence_dir / "sorted_records.csv"
    sorted_file.write_text(sorted_text, encoding="utf-8")

    is_sorted = validate(str(sorted_file))

    (evidence_dir / "paxos_messages.log").write_text("\n".join(dfs.paxos.message_log) + "\n", encoding="utf-8")
    (evidence_dir / "chord_topology.json").write_text(
        json.dumps(dfs.chord.describe_topology(), indent=2) + "\n", encoding="utf-8"
    )
    (evidence_dir / "sorted_check.txt").write_text(
        f"sorted={is_sorted}\nrecords={sort_stats['output_records']}\n", encoding="utf-8"
    )
    (evidence_dir / "dfs_stats.json").write_text(
        json.dumps(
            {
                "input": dfs.stat("records.csv"),
                "output": dfs.stat("sorted_records.csv"),
                "sort": sort_stats,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(f"Evidence generated in: {evidence_dir}")


if __name__ == "__main__":
    main()
