# Design Report: Chord-Based DFS with Simplified Paxos

Yann Vermeulen, Luke Nguyen, Jonathan Corona

## 1. Project Objective

This project extends a Chord-style distributed hash table into a simple distributed file system (DFS) that supports:

- deterministic metadata and page placement,
- core file operations over distributed content,
- distributed sorting over records split across pages,
- replicated metadata update ordering through a simplified Paxos-style protocol.

The implementation is designed to be easy to inspect and demonstrate in a classroom environment while preserving the core distributed-systems ideas from the assignment.

## 2. System Architecture

The system is organized in layers:

1. CLI Layer: user commands (`touch`, `append`, `read`, `sort`, etc.).
2. DFS Layer: file abstraction (metadata + pages).
3. Replication Layer: simplified Paxos ordering for DFS update operations.
4. Chord Layer: successor-based key routing and replicated placement.
5. Local Node Storage: per-node key/value memory store.

Code mapping:

- Chord: `dfs_chord/chord.py`
- Paxos: `dfs_chord/paxos.py`
- DFS: `dfs_chord/dfs.py`
- CLI / demo shell: `dfs_chord/cli.py`

## 3. Chord Integration and Routing

### 3.1 Identifier Space

The ring uses an `m`-bit ID space (`m = 16` by default). A stable SHA-1 based hash is reduced modulo `2^m`.

For any key `k`, Chord placement uses the first node with ID `>= k`, wrapping to the smallest node if needed.

### 3.2 Deterministic Keys

The DFS uses deterministic key construction:

- metadata key: `hash("metadata:" + filename)`
- page key: `hash(filename + ":" + page_no)`

Determinism guarantees that any peer can recompute where metadata/pages should live.

### 3.3 Replicated Placement

Objects are stored on a successor chain of length 3 (`replica_count = 3`).

- primary replica: successor of object key,
- secondary replicas: next successors on ring.

This provides basic resilience in the crash-failure model when one replica is unavailable.

### 3.4 Finger Tables

Finger tables are generated and exposed for debugging and reporting. The current simulation uses direct successor lookup in memory, but finger table state is still available for topology inspection and logs.

## 4. DFS Data Model

Each logical file is represented by:

1. One metadata object.
2. Zero or more page objects.

Metadata fields:

- `filename`: logical name,
- `size_bytes`: total file size,
- `num_pages`: number of pages,
- `pages`: ordered list of page descriptors,
- `version`: incremented on updates.

Page descriptor fields:

- `page_no`: logical page index,
- `guid`: deterministic page key,
- `replicas`: list of node IDs used for placement.

Page contents are byte chunks written from appended local input files.

## 5. DFS API Behavior

Implemented API operations:

- `touch(filename)`: creates metadata-only file.
- `append(filename, local_path)`: chunks local file into pages and updates metadata.
- `read(filename)`: reconstructs full file by ordered page fetch.
- `head(filename, n)`: first `n` text lines.
- `tail(filename, n)`: last `n` text lines.
- `delete_file(filename)`: removes metadata + all page replicas.
- `ls()`: returns known file names.
- `stat(filename)`: returns metadata object.
- `sort_file(filename, output_filename)`: distributed sort workflow.

### 5.1 Metadata Versioning

Metadata includes a version field incremented for mutating operations (`append`, `delete`). This is useful for debugging and validating ordering behavior.

## 6. Distributed Sorting Strategy

Input format is `key,value` per line.

Sorting pipeline:

1. Read all input pages from DFS.
2. Parse each record `(key, value)`.
3. Compute `hash(key)` and route record to the successor peer partition.
4. Maintain sorted local partition state at each responsible peer.
5. Merge partition results into one globally sorted sequence.
6. Store merged output as a new DFS file.

Correctness requirements satisfied:

- all input records appear in output,
- output ordering is globally nondecreasing by `(key, value)`.

Validation utility (`tools/validate_sorted.py`) checks this condition for produced outputs.

## 7. Simplified Paxos Replication Design

### 7.1 Roles and State

The replication group contains at least 3 replicas.

Each operation carries:

- slot number (`slot`),
- proposal/ballot number (`ballot`),
- deterministic operation payload.

Replica state includes:

- `promised_ballot`,
- accepted operations per slot,
- learned operations per slot.

### 7.2 Message Flow

For each DFS update operation:

1. leader sends `ACCEPT(slot, ballot, op)` to all replicas,
2. if a majority accepts, leader sends `LEARN(slot, ballot, op)`,
3. operation is committed when a majority learns,
4. committed operations are appended in slot order.

This ensures a common ordered commit log under the assignment's simplified rule set.

### 7.3 Fault Assumptions

Assumed model:

- crash failures only,
- no Byzantine behavior,
- delayed/lost/reordered/duplicated messages possible,
- corrupted messages discarded.

The implementation includes a configurable drop rate to simulate message loss in tests.

## 8. End-to-End Example Scenario

Demonstration sequence:

1. create `records.csv` (`touch`),
2. append `samples/input_records.csv` (`append`),
3. sort into `sorted_records.csv` (`sort_file`),
4. verify order with head/read + validator,
5. inspect Paxos logs for ACCEPT/LEARN/COMMIT traces.

Expected artifacts are generated under `evidence/` with the provided script.

## 9. Testing and Evidence

Evidence generation command:

`python3 tools/generate_evidence.py`

Produced files:

- `evidence/paxos_messages.log`
- `evidence/chord_topology.json`
- `evidence/dfs_stats.json`
- `evidence/sorted_records.csv`
- `evidence/sorted_check.txt`

These files provide traceable proof for:

- ring topology,
- replicated update messaging,
- DFS metadata/page stats,
- final sort correctness.

## 10. Limitations

Current baseline limitations:

- single-process simulation (no inter-process transport),
- in-memory data only (no durable recovery),
- static leader (no election),
- simplified Paxos flow (no separate prepare/promise phase).

These choices were made to keep the implementation compact and pedagogically clear.

## 11. Future Improvements

High-value next steps:

1. move peers/replicas to separate processes using sockets, RPC, or ZeroMQ,
2. add write-ahead log + snapshot recovery,
3. support leader re-election and retry logic after partial failures,
4. add anti-entropy repair for temporary divergence,
5. extend test suite with deterministic fault-injection campaigns.

## 12. Conclusion

The project demonstrates how to layer an application-level distributed file system on top of a DHT, including deterministic key placement, paged content management, distributed sorting by key routing, and majority-based ordered replication for updates.

Even in simplified form, the implementation captures the essential distributed systems properties expected by the assignment: routing correctness, partitioned computation, and replicated operation ordering under crash-oriented fault assumptions.
