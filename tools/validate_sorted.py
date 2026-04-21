from __future__ import annotations

import argparse


def validate(path: str) -> bool:
    with open(path, "r", encoding="utf-8") as f:
        rows = [line.strip() for line in f if line.strip()]

    parsed = []
    for row in rows:
        key, value = row.split(",", 1)
        parsed.append((key, value))

    ok = all(parsed[i] <= parsed[i + 1] for i in range(len(parsed) - 1))
    return ok


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate sorted key,value file")
    parser.add_argument("path")
    args = parser.parse_args()

    result = validate(args.path)
    print("sorted" if result else "not sorted")
    raise SystemExit(0 if result else 1)


if __name__ == "__main__":
    main()
