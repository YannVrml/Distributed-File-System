from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Operation:
    slot: int
    ballot: int
    payload: dict


@dataclass
class PaxosReplica:
    replica_id: str
    promised_ballot: int = -1
    accepted: Dict[int, Operation] = field(default_factory=dict)
    learned: Dict[int, Operation] = field(default_factory=dict)

    def on_accept(self, op: Operation) -> bool:
        if op.ballot < self.promised_ballot:
            return False
        self.promised_ballot = op.ballot
        self.accepted[op.slot] = op
        return True

    def on_learn(self, op: Operation) -> bool:
        self.learned[op.slot] = op
        return True


class PaxosGroup:
    def __init__(
        self,
        replica_ids: List[str],
        leader_id: Optional[str] = None,
        drop_rate: float = 0.0,
        seed: int = 327,
    ) -> None:
        if len(replica_ids) < 3:
            raise ValueError("At least 3 replicas are required")

        self.replicas = {rid: PaxosReplica(replica_id=rid) for rid in replica_ids}
        self.replica_ids = replica_ids
        self.leader_id = leader_id or replica_ids[0]
        self.drop_rate = drop_rate
        self.rand = random.Random(seed)

        self.quorum = len(replica_ids) // 2 + 1
        self.slot = 0
        self.ballot = 0
        self.commit_log: List[Operation] = []
        self.message_log: List[str] = []

    def _delivered(self) -> bool:
        return self.rand.random() >= self.drop_rate

    def propose(self, payload: dict) -> bool:
        self.slot += 1
        self.ballot += 1
        op = Operation(slot=self.slot, ballot=self.ballot, payload=payload)

        accepts = 0
        for rid in self.replica_ids:
            self.message_log.append(f"ACCEPT(slot={op.slot}, ballot={op.ballot}) -> {rid}")
            if not self._delivered():
                self.message_log.append(f"DROP ACCEPT slot={op.slot} to {rid}")
                continue
            if self.replicas[rid].on_accept(op):
                accepts += 1

        if accepts < self.quorum:
            self.message_log.append(f"REJECT slot={op.slot}, accepts={accepts}, quorum={self.quorum}")
            return False

        learns = 0
        for rid in self.replica_ids:
            self.message_log.append(f"LEARN(slot={op.slot}, ballot={op.ballot}) -> {rid}")
            if not self._delivered():
                self.message_log.append(f"DROP LEARN slot={op.slot} to {rid}")
                continue
            if self.replicas[rid].on_learn(op):
                learns += 1

        if learns >= self.quorum:
            self.commit_log.append(op)
            self.message_log.append(f"COMMIT slot={op.slot}, learns={learns}")
            return True

        self.message_log.append(f"NO_COMMIT slot={op.slot}, learns={learns}")
        return False
