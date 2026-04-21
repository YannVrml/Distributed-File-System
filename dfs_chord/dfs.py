from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from .chord import ChordRing, stable_hash
from .paxos import PaxosGroup


class DFS:
    def __init__(
        self,
        chord: ChordRing,
        paxos: PaxosGroup,
        page_size: int = 4096,
        replica_count: int = 3,
    ) -> None:
        self.chord = chord
        self.paxos = paxos
        self.page_size = page_size
        self.replica_count = replica_count
        self._metadata_cache: Dict[str, dict] = {}
        self._file_index: List[str] = []

    @staticmethod
    def _metadata_key(filename: str) -> int:
        return stable_hash(f"metadata:{filename}")

    @staticmethod
    def _page_key(filename: str, page_no: int) -> int:
        return stable_hash(f"{filename}:{page_no}")

    def _persist_metadata(self, metadata: dict) -> None:
        payload = json.dumps(metadata, sort_keys=True).encode("utf-8")
        key = self._metadata_key(metadata["filename"])
        self.chord.put_replicated(key, payload, replicas=self.replica_count)
        self._metadata_cache[metadata["filename"]] = metadata

    def _load_metadata(self, filename: str) -> Optional[dict]:
        if filename in self._metadata_cache:
            return self._metadata_cache[filename]
        key = self._metadata_key(filename)
        raw = self.chord.get_replicated(key, replicas=self.replica_count)
        if raw is None:
            return None
        metadata = json.loads(raw.decode("utf-8"))
        self._metadata_cache[filename] = metadata
        return metadata

    def touch(self, filename: str) -> bool:
        if self._load_metadata(filename) is not None:
            return False

        metadata = {
            "filename": filename,
            "size_bytes": 0,
            "num_pages": 0,
            "pages": [],
            "version": 1,
        }

        committed = self.paxos.propose({"op": "touch", "filename": filename, "version": 1})
        if not committed:
            return False

        self._persist_metadata(metadata)
        if filename not in self._file_index:
            self._file_index.append(filename)
            self._file_index.sort()
        return True

    def append(self, filename: str, local_path: str) -> int:
        metadata = self._load_metadata(filename)
        if metadata is None:
            raise FileNotFoundError(f"Distributed file not found: {filename}")

        content = Path(local_path).read_bytes()
        old_pages = metadata["num_pages"]
        written = 0

        for offset in range(0, len(content), self.page_size):
            chunk = content[offset : offset + self.page_size]
            page_no = metadata["num_pages"]
            page_key = self._page_key(filename, page_no)
            replica_nodes = self.chord.put_replicated(page_key, chunk, replicas=self.replica_count)
            metadata["pages"].append(
                {
                    "page_no": page_no,
                    "guid": str(page_key),
                    "replicas": [str(r) for r in replica_nodes],
                }
            )
            metadata["num_pages"] += 1
            metadata["size_bytes"] += len(chunk)
            written += len(chunk)

        metadata["version"] += 1
        committed = self.paxos.propose(
            {
                "op": "append",
                "filename": filename,
                "from_page": old_pages,
                "to_page": metadata["num_pages"] - 1,
                "new_size": metadata["size_bytes"],
                "version": metadata["version"],
            }
        )
        if not committed:
            raise RuntimeError("Paxos failed to commit append operation")

        self._persist_metadata(metadata)
        return written

    def read(self, filename: str) -> str:
        metadata = self._load_metadata(filename)
        if metadata is None:
            raise FileNotFoundError(f"Distributed file not found: {filename}")

        chunks = []
        for page in sorted(metadata["pages"], key=lambda x: x["page_no"]):
            page_key = int(page["guid"])
            raw = self.chord.get_replicated(page_key, replicas=self.replica_count)
            if raw is None:
                raise RuntimeError(f"Missing page: {page_key}")
            chunks.append(raw)

        return b"".join(chunks).decode("utf-8")

    def head(self, filename: str, n: int) -> str:
        return "\n".join(self.read(filename).splitlines()[:n])

    def tail(self, filename: str, n: int) -> str:
        return "\n".join(self.read(filename).splitlines()[-n:])

    def delete_file(self, filename: str) -> bool:
        metadata = self._load_metadata(filename)
        if metadata is None:
            return False

        committed = self.paxos.propose({"op": "delete", "filename": filename, "version": metadata["version"] + 1})
        if not committed:
            return False

        for page in metadata["pages"]:
            self.chord.delete_replicated(int(page["guid"]), replicas=self.replica_count)

        self.chord.delete_replicated(self._metadata_key(filename), replicas=self.replica_count)
        self._metadata_cache.pop(filename, None)
        self._file_index = [f for f in self._file_index if f != filename]
        return True

    def ls(self) -> List[str]:
        return sorted(self._file_index)

    def stat(self, filename: str) -> dict:
        metadata = self._load_metadata(filename)
        if metadata is None:
            raise FileNotFoundError(f"Distributed file not found: {filename}")
        return metadata

    def sort_file(self, filename: str, output_filename: str) -> dict:
        raw = self.read(filename)
        records = []
        for line in raw.splitlines():
            if not line.strip():
                continue
            key, value = line.split(",", 1)
            records.append((key.strip(), value.strip()))

        partitions: Dict[int, List[tuple]] = {node.node_id: [] for node in self.chord.nodes}
        for key, value in records:
            node = self.chord.locate_successor(stable_hash(key))
            partitions[node.node_id].append((key, value))

        for node_id in partitions:
            partitions[node_id].sort(key=lambda kv: (kv[0], kv[1]))

        global_sorted = sorted((kv for values in partitions.values() for kv in values), key=lambda kv: (kv[0], kv[1]))
        out_text = "\n".join(f"{k},{v}" for k, v in global_sorted) + ("\n" if global_sorted else "")

        temp_path = Path(".dfs_sorted_tmp.csv")
        temp_path.write_text(out_text, encoding="utf-8")
        try:
            self.delete_file(output_filename)
            self.touch(output_filename)
            self.append(output_filename, str(temp_path))
        finally:
            if temp_path.exists():
                temp_path.unlink()

        return {
            "input_records": len(records),
            "output_records": len(global_sorted),
            "partitions": {str(k): len(v) for k, v in partitions.items()},
        }
