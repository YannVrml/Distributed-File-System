from __future__ import annotations

import bisect
import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional


def stable_hash(value: str, bits: int = 16) -> int:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()
    return int(digest, 16) % (2 ** bits)


@dataclass
class ChordNode:
    node_id: int
    m_bits: int = 16
    data: Dict[int, bytes] = field(default_factory=dict)

    def put(self, key: int, value: bytes) -> None:
        self.data[key] = value

    def get(self, key: int) -> Optional[bytes]:
        return self.data.get(key)

    def delete(self, key: int) -> None:
        self.data.pop(key, None)


class ChordRing:
    def __init__(self, node_count: int = 5, m_bits: int = 16) -> None:
        if node_count < 1:
            raise ValueError("node_count must be >= 1")
        self.m_bits = m_bits
        self.max_id = 2 ** m_bits

        ids = sorted({stable_hash(f"node:{i}", m_bits) for i in range(node_count)})
        while len(ids) < node_count:
            ids.append(stable_hash(f"node:{len(ids)}:x", m_bits))
            ids = sorted(set(ids))

        self.nodes: List[ChordNode] = [ChordNode(node_id=i, m_bits=m_bits) for i in sorted(ids)]
        self.node_ids = [n.node_id for n in self.nodes]
        self.finger_tables: Dict[int, List[int]] = {}
        self._build_finger_tables()

    def _build_finger_tables(self) -> None:
        for node in self.nodes:
            fingers = []
            for i in range(self.m_bits):
                start = (node.node_id + (2 ** i)) % self.max_id
                fingers.append(self.locate_successor(start).node_id)
            self.finger_tables[node.node_id] = fingers

    def locate_successor(self, key: int) -> ChordNode:
        idx = bisect.bisect_left(self.node_ids, key)
        if idx == len(self.nodes):
            idx = 0
        return self.nodes[idx]

    def successor_chain(self, key: int, replicas: int = 3) -> List[ChordNode]:
        if replicas < 1:
            raise ValueError("replicas must be >= 1")
        start = self.locate_successor(key)
        start_idx = self.node_ids.index(start.node_id)
        out = []
        for i in range(min(replicas, len(self.nodes))):
            out.append(self.nodes[(start_idx + i) % len(self.nodes)])
        return out

    def put_replicated(self, key: int, value: bytes, replicas: int = 3) -> List[int]:
        targets = self.successor_chain(key, replicas=replicas)
        for n in targets:
            n.put(key, value)
        return [n.node_id for n in targets]

    def get_replicated(self, key: int, replicas: int = 3) -> Optional[bytes]:
        for n in self.successor_chain(key, replicas=replicas):
            value = n.get(key)
            if value is not None:
                return value
        return None

    def delete_replicated(self, key: int, replicas: int = 3) -> None:
        for n in self.successor_chain(key, replicas=replicas):
            n.delete(key)

    def describe_topology(self) -> List[dict]:
        out = []
        for i, node in enumerate(self.nodes):
            successor = self.nodes[(i + 1) % len(self.nodes)].node_id
            predecessor = self.nodes[(i - 1) % len(self.nodes)].node_id
            out.append(
                {
                    "node_id": node.node_id,
                    "successor": successor,
                    "predecessor": predecessor,
                    "fingers": self.finger_tables[node.node_id][: min(6, self.m_bits)],
                }
            )
        return out
