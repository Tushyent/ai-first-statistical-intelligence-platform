from __future__ import annotations

import json
from itertools import product
from pathlib import Path
from typing import Any

import networkx as nx

from .models import Concept, Relationship


def _edge_is_allowed(data: dict[str, Any], include_hypotheses: bool) -> bool:
    """Apply the shared causal-boundary rule to an individual graph edge."""
    return include_hypotheses or (
        data.get("relationship_type") != "causal_hypothesis"
        and data.get("classification") != "causal"
    )


def build_graph(concepts: list[Concept], relationships: list[Relationship]) -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    for concept in concepts:
        graph.add_node(concept.id, **concept.model_dump(mode="json"))
    for rel in relationships:
        if rel.source_id not in graph or rel.target_id not in graph:
            raise ValueError(f"Relationship {rel.id} references an unknown concept")
        graph.add_edge(rel.source_id, rel.target_id, key=rel.id, **rel.model_dump(mode="json"))
    return graph


def find_paths(graph: nx.MultiDiGraph, source: str, target: str, max_depth: int = 6, include_hypotheses: bool = False) -> list[list[str]]:
    if source not in graph or target not in graph:
        return []
    allowed = nx.subgraph_view(
        graph,
        filter_edge=lambda u, v, k: _edge_is_allowed(graph.edges[u, v, k], include_hypotheses),
    )
    try:
        paths: list[list[str]] = []
        seen: set[tuple[str, ...]] = set()
        for path in nx.all_simple_paths(allowed, source, target, cutoff=max_depth):
            signature = tuple(path)
            if signature in seen:
                continue
            seen.add(signature)
            paths.append(path)
            if len(paths) >= 20:
                break
        return paths
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []


def path_evidence(
    graph: nx.MultiDiGraph,
    path: list[str],
    include_hypotheses: bool = False,
) -> list[dict[str, Any]]:
    rows = []
    for hop_index, (left, right) in enumerate(zip(path, path[1:]), start=1):
        edge_map = graph.get_edge_data(left, right, default={})
        available_edges = [
            (edge_key, data)
            for edge_key, data in edge_map.items()
            if _edge_is_allowed(data, include_hypotheses)
        ]
        available_edges.sort(key=lambda item: str(item[0]))
        parallel_count = len(available_edges)
        for edge_key, data in available_edges:
            # MultiDiGraph topology and key are canonical; do not trust duplicated
            # identity/end-point attributes that may have come from imported data.
            row = {
                "id": str(edge_key),
                "edge_key": str(edge_key),
                "hop_index": hop_index,
                "parallel_edge_count": parallel_count,
                "edge_is_alternative": parallel_count > 1,
                "source": left,
                "target": right,
                "relationship_type": data["relationship_type"],
                "classification": data["classification"],
                "description": data["description"],
                "evidence_refs": list(data["evidence_refs"]),
                "evidence_grade": data["evidence_grade"],
                "confidence": data.get("confidence"),
                "observed_or_inferred": data.get("observed_or_inferred"),
                "validation_status": data["validation_status"],
                "method": data.get("method"),
            }
            rows.append(row)
    return rows


def edge_specific_paths(
    graph: nx.MultiDiGraph,
    node_paths: list[list[str]],
    include_hypotheses: bool = False,
    max_results: int = 20,
) -> list[dict[str, Any]]:
    """Expand node paths into bounded, exact relationship-ID paths.

    Each returned path has exactly one relationship per hop. Parallel edges are
    represented as distinct alternatives instead of unioning their evidence.
    """
    results: list[dict[str, Any]] = []
    for nodes in node_paths:
        per_hop: list[list[dict[str, Any]]] = []
        for source, target in zip(nodes, nodes[1:]):
            candidates = []
            for edge_id, attrs in graph.get_edge_data(source, target, default={}).items():
                relationship_type = attrs.get("relationship_type")
                if not _edge_is_allowed(attrs, include_hypotheses):
                    continue
                # Graph topology is authoritative; edge attributes may contain
                # untrusted or stale identity/end-point fields from imported data.
                candidates.append({**attrs, "id": str(edge_id), "edge_key": str(edge_id),
                                   "source": source, "target": target})
            candidates.sort(key=lambda item: str(item.get("id", "")))
            if not candidates:
                per_hop = []
                break
            per_hop.append(candidates)
        if not per_hop:
            continue
        for selected in product(*per_hop):
            results.append({"node_ids": nodes, "edges": list(selected)})
            if len(results) >= max_results:
                return results
    return results


def export_graph(graph: nx.MultiDiGraph, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "nodes": [{"id": node, **attrs} for node, attrs in graph.nodes(data=True)],
        "edges": [{"source": u, "target": v, **attrs} for u, v, attrs in graph.edges(data=True)],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

