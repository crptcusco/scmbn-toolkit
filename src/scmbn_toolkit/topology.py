"""Directed global network topology generators and structural graph metrics.

Pure-Python implementation supporting all SC-MBN topology identifiers (1..10)
with deterministic seeding and incremental growth (`add_node`, `add_edge`) for
longitudinal scaling experiments.
"""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field
import math
import random
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

Edge = Tuple[int, int]

ALLOWED_TOPOLOGIES: Dict[int, str] = {
    1: "complete",
    2: "aleatory_fixed",
    3: "cycle",
    4: "path",
    7: "dorogovtsev_mendes",
    8: "small_world",
    9: "scale_free",
    10: "random",
}


@dataclass
class GlobalTopology:
    """Directed graph topology with 1-based node indices."""

    v_topology: int
    n_nodes: int
    edges: List[Edge] = field(default_factory=list)
    seed: Optional[int] = None
    _rng: random.Random = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    @property
    def nodes(self) -> List[int]:
        return list(range(1, self.n_nodes + 1))

    def has_edge(self, u: int, v: int) -> bool:
        return (u, v) in self.edges

    def in_degrees(self) -> Dict[int, int]:
        deg = {u: 0 for u in self.nodes}
        for _, v in self.edges:
            deg[v] = deg.get(v, 0) + 1
        return deg

    def out_degrees(self) -> Dict[int, int]:
        deg = {u: 0 for u in self.nodes}
        for u, _ in self.edges:
            deg[u] = deg.get(u, 0) + 1
        return deg

    def add_node(self) -> int:
        """Incrementally add one node while preserving the topology family."""
        raise NotImplementedError(f"Incremental add_node not defined for topology {self.v_topology}")

    def add_random_edge(self) -> Optional[Edge]:
        """Incrementally add a valid directed edge (used by edge-growth experiments)."""
        candidates = [
            (u, v)
            for u in self.nodes
            for v in self.nodes
            if u != v and (u, v) not in self.edges
        ]
        if not candidates:
            return None
        edge = self._rng.choice(candidates)
        self.edges.append(edge)
        return edge

    def metrics(self) -> Dict[str, float]:
        """Compute structural graph descriptors (density, cyclomatic number, degrees, WCC/SCC)."""
        n = self.n_nodes
        m = len(self.edges)
        in_d = list(self.in_degrees().values())
        out_d = list(self.out_degrees().values())

        # Weakly connected components via BFS on undirected projection
        undir: Dict[int, Set[int]] = {u: set() for u in self.nodes}
        adj: Dict[int, List[int]] = {u: [] for u in self.nodes}
        for u, v in self.edges:
            undir[u].add(v)
            undir[v].add(u)
            adj[u].append(v)

        visited: Set[int] = set()
        wcc = 0
        for start in self.nodes:
            if start in visited:
                continue
            wcc += 1
            q = deque([start])
            visited.add(start)
            while q:
                cur = q.popleft()
                for nxt in undir[cur]:
                    if nxt not in visited:
                        visited.add(nxt)
                        q.append(nxt)

        # Strongly connected components (Tarjan)
        scc = _count_scc(self.nodes, adj)
        max_possible = n * (n - 1)
        density = (m / max_possible) if max_possible > 0 else 0.0
        cyclomatic = max(0, m - n + wcc)

        return {
            "n_nodes": float(n),
            "n_edges": float(m),
            "density": density,
            "cyclomatic_number": float(cyclomatic),
            "wcc_count": float(wcc),
            "scc_count": float(scc),
            "mean_in_degree": (sum(in_d) / n) if n else 0.0,
            "max_in_degree": float(max(in_d)) if in_d else 0.0,
            "mean_out_degree": (sum(out_d) / n) if n else 0.0,
            "max_out_degree": float(max(out_d)) if out_d else 0.0,
        }


def _count_scc(nodes: Sequence[int], adj: Dict[int, List[int]]) -> int:
    index_counter = 0
    indices: Dict[int, int] = {}
    lowlink: Dict[int, int] = {}
    stack: List[int] = []
    on_stack: Set[int] = set()
    scc_count = 0

    def strongconnect(v: int) -> None:
        nonlocal index_counter, scc_count
        indices[v] = index_counter
        lowlink[v] = index_counter
        index_counter += 1
        stack.append(v)
        on_stack.add(v)

        for w in adj.get(v, []):
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])

        if lowlink[v] == indices[v]:
            scc_count += 1
            while True:
                w = stack.pop()
                on_stack.remove(w)
                if w == v:
                    break

    for node in nodes:
        if node not in indices:
            strongconnect(node)
    return scc_count


class PathDigraph(GlobalTopology):
    def __init__(self, n_nodes: int, seed: Optional[int] = None) -> None:
        edges = [(i, i + 1) for i in range(1, n_nodes)]
        super().__init__(v_topology=4, n_nodes=n_nodes, edges=edges, seed=seed)

    def add_node(self) -> int:
        new_node = self.n_nodes + 1
        if self.n_nodes >= 1:
            self.edges.append((self.n_nodes, new_node))
        self.n_nodes = new_node
        return new_node


class CycleDigraph(GlobalTopology):
    def __init__(self, n_nodes: int, seed: Optional[int] = None) -> None:
        edges = [(i, i + 1) for i in range(1, n_nodes)]
        if n_nodes >= 2:
            edges.append((n_nodes, 1))
        super().__init__(v_topology=3, n_nodes=n_nodes, edges=edges, seed=seed)

    def add_node(self) -> int:
        new_node = self.n_nodes + 1
        if self.n_nodes >= 2 and (self.n_nodes, 1) in self.edges:
            self.edges.remove((self.n_nodes, 1))
            self.edges.append((self.n_nodes, new_node))
            self.edges.append((new_node, 1))
        elif self.n_nodes == 1:
            self.edges.extend([(1, 2), (2, 1)])
        self.n_nodes = new_node
        return new_node


class CompleteDigraph(GlobalTopology):
    def __init__(self, n_nodes: int, seed: Optional[int] = None) -> None:
        edges = [(i, j) for i in range(1, n_nodes + 1) for j in range(1, n_nodes + 1) if i != j]
        super().__init__(v_topology=1, n_nodes=n_nodes, edges=edges, seed=seed)

    def add_node(self) -> int:
        new_node = self.n_nodes + 1
        for u in range(1, new_node):
            self.edges.append((u, new_node))
            self.edges.append((new_node, u))
        self.n_nodes = new_node
        return new_node


class AleatoryFixedDigraph(GlobalTopology):
    """Weakly connected random digraph with bounded in-degree/edge count."""

    def __init__(
        self, n_nodes: int, n_edges: Optional[int] = None, seed: Optional[int] = None
    ) -> None:
        super().__init__(v_topology=2, n_nodes=n_nodes, edges=[], seed=seed)
        target_edges = n_edges if (n_edges is not None and n_edges > 0) else n_nodes
        max_edges = min(2 * n_nodes, n_nodes * (n_nodes - 1))
        target_edges = min(target_edges, max_edges)

        edge_set: Set[Edge] = set()
        # Spanning tree guarantees weak connectivity
        for i in range(2, n_nodes + 1):
            u = self._rng.randint(1, i - 1)
            edge_set.add((u, i))

        attempts = 0
        max_attempts = max(100, n_nodes * 20)
        while len(edge_set) < target_edges and attempts < max_attempts:
            u, v = self._rng.sample(self.nodes, 2)
            edge_set.add((u, v))
            attempts += 1

        self.edges = sorted(edge_set)

    def add_node(self) -> int:
        new_node = self.n_nodes + 1
        in_deg = self.in_degrees()
        if self.edges:
            removed = self._rng.choice(self.edges)
            self.edges.remove(removed)
        u = self._rng.choice(self.nodes)
        self.edges.append((u, new_node))

        low_in = [v for v in self.nodes if in_deg.get(v, 0) < 2]
        v_target = self._rng.choice(low_in if low_in else self.nodes)
        self.edges.append((new_node, v_target))
        self.n_nodes = new_node
        return new_node

    def add_random_edge(self, max_in_degree: int = 2) -> Optional[Edge]:
        in_deg = self.in_degrees()
        candidates = [
            (u, v)
            for u in self.nodes
            for v in self.nodes
            if u != v and (u, v) not in self.edges and in_deg.get(v, 0) < max_in_degree
        ]
        if not candidates:
            return super().add_random_edge()
        edge = self._rng.choice(candidates)
        self.edges.append(edge)
        return edge


class DorogovtsevMendesDigraph(GlobalTopology):
    def __init__(self, n_nodes: int, seed: Optional[int] = None) -> None:
        if n_nodes < 3:
            raise ValueError("Dorogovtsev-Mendes requires at least 3 nodes.")
        edges = [(1, 2), (2, 3), (3, 1)]
        super().__init__(v_topology=7, n_nodes=3, edges=edges, seed=seed)
        while self.n_nodes < n_nodes:
            self.add_node()

    def add_node(self) -> int:
        new_node = self.n_nodes + 1
        u, v = self._rng.choice(self.edges)
        self.edges.append((new_node, u))
        self.edges.append((new_node, v))
        self.n_nodes = new_node
        return new_node


class SmallWorldDigraph(GlobalTopology):
    def __init__(
        self,
        n_nodes: int,
        k_neighbors: int = 2,
        p_rewire: float = 0.5,
        seed: Optional[int] = None,
    ) -> None:
        super().__init__(v_topology=8, n_nodes=n_nodes, edges=[], seed=seed)
        half_k = max(1, k_neighbors // 2)
        edges: List[Edge] = []
        for i in range(1, n_nodes + 1):
            for j in range(1, half_k + 1):
                nb = ((i - 1 + j) % n_nodes) + 1
                if nb != i:
                    edges.append((i, nb))

        rewired: Set[Edge] = set()
        for u, v in edges:
            if self._rng.random() < p_rewire:
                choices = [cand for cand in self.nodes if cand != u and (u, cand) not in rewired]
                if choices:
                    v = self._rng.choice(choices)
            rewired.add((u, v))
        self.edges = sorted(rewired)


class ScaleFreeDigraph(GlobalTopology):
    def __init__(
        self, n_nodes: int, m_edges: int = 2, seed: Optional[int] = None
    ) -> None:
        super().__init__(v_topology=9, n_nodes=n_nodes, edges=[], seed=seed)
        m0 = min(n_nodes, m_edges + 1)
        edges: Set[Edge] = set()
        for i in range(1, m0 + 1):
            for j in range(i + 1, m0 + 1):
                edges.add((i, j))

        deg: Counter[int] = Counter()
        for u, v in edges:
            deg[u] += 1
            deg[v] += 1

        for new_node in range(m0 + 1, n_nodes + 1):
            pool: List[int] = []
            for existing in range(1, new_node):
                pool.extend([existing] * max(1, deg[existing]))
            targets: Set[int] = set()
            while len(targets) < min(m_edges, new_node - 1) and pool:
                targets.add(self._rng.choice(pool))
            for t in targets:
                edges.add((new_node, t))
                deg[new_node] += 1
                deg[t] += 1

        self.edges = sorted(edges)


class RandomDigraph(GlobalTopology):
    def __init__(
        self, n_nodes: int, p_edge: float = 0.5, seed: Optional[int] = None
    ) -> None:
        super().__init__(v_topology=10, n_nodes=n_nodes, edges=[], seed=seed)
        self.edges = [
            (u, v)
            for u in self.nodes
            for v in self.nodes
            if u != v and self._rng.random() < p_edge
        ]


def generate_topology(
    v_topology: int,
    n_nodes: int,
    n_edges: Optional[int] = None,
    seed: Optional[int] = None,
    **kwargs: float,
) -> GlobalTopology:
    """Factory creating a directed GlobalTopology instance by numeric topology ID."""
    if v_topology not in ALLOWED_TOPOLOGIES:
        raise ValueError(
            f"Unsupported v_topology={v_topology}. Allowed: {sorted(ALLOWED_TOPOLOGIES)}"
        )
    if n_nodes < 2:
        raise ValueError(f"n_nodes must be >= 2, got {n_nodes}")

    if v_topology == 1:
        return CompleteDigraph(n_nodes=n_nodes, seed=seed)
    if v_topology == 2:
        return AleatoryFixedDigraph(n_nodes=n_nodes, n_edges=n_edges, seed=seed)
    if v_topology == 3:
        return CycleDigraph(n_nodes=n_nodes, seed=seed)
    if v_topology == 4:
        return PathDigraph(n_nodes=n_nodes, seed=seed)
    if v_topology == 7:
        return DorogovtsevMendesDigraph(n_nodes=n_nodes, seed=seed)
    if v_topology == 8:
        return SmallWorldDigraph(
            n_nodes=n_nodes,
            k_neighbors=int(kwargs.get("k_neighbors", 2)),
            p_rewire=float(kwargs.get("p_rewire", 0.5)),
            seed=seed,
        )
    if v_topology == 9:
        return ScaleFreeDigraph(
            n_nodes=n_nodes, m_edges=int(kwargs.get("m_edges", 2)), seed=seed
        )
    return RandomDigraph(
        n_nodes=n_nodes, p_edge=float(kwargs.get("p_edge", 0.5)), seed=seed
    )
