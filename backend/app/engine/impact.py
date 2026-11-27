
from __future__ import annotations

from dataclasses import dataclass

import networkx as nx

from .graph import GraphAnalysis


# =========================================================
# DATA STRUCTURES
# =========================================================

@dataclass(frozen=True, slots=True)
class ImpactedModule:
    """One module potentially affected by a selected change."""

    module_name: str
    path: str

    relationship: str
    dependency_distance: int
    priority_rank: int

    fan_in: int
    fan_out: int
    betweenness_centrality: float

    is_in_cycle: bool


@dataclass(frozen=True, slots=True)
class ChangeImpactAnalysis:
    """Complete potential change-impact analysis."""

    selected_module: str

    total_modules: int
    direct_dependents: int
    transitive_dependents: int
    total_affected_modules: int

    blast_radius_percentage: float

    selected_module_in_cycle: bool
    related_circular_component: tuple[str, ...]

    affected_modules: tuple[ImpactedModule, ...]


# =========================================================
# MAIN IMPACT ANALYSIS
# =========================================================

def analyze_change_impact(
    graph_analysis: GraphAnalysis,
    module_name: str,
) -> ChangeImpactAnalysis:
    """
    Analyze which project modules may be affected by
    a change to the selected module.

    Graph direction:
        importer -> imported module

    Therefore:
        Direct dependents are predecessors of the selected node.
        Transitive dependents are modules with a reverse path
        to the selected node.

    This is a static structural analysis. It does not guarantee
    that every dependent module will experience a runtime failure.
    """

    # -----------------------------------------------------
    # 1. VALIDATE INPUT
    # -----------------------------------------------------

    if not isinstance(module_name, str) or not module_name.strip():
        raise ValueError(
            "Module name cannot be empty."
        )

    module_name = module_name.strip()

    graph = graph_analysis.graph

    if module_name not in graph:
        raise ValueError(
            f"Module '{module_name}' was not found in the dependency graph."
        )

    # -----------------------------------------------------
    # 2. COLLECT NODE INFORMATION
    # -----------------------------------------------------

    node_information = {
        node.module_name: node
        for node in graph_analysis.nodes
    }

    selected_node = node_information.get(module_name)

    if selected_node is None:
        raise ValueError(
            f"Module metadata unavailable for '{module_name}'."
        )

    # -----------------------------------------------------
    # 3. REVERSE THE DEPENDENCY GRAPH
    # -----------------------------------------------------

    # Original:
    # dashboard -> ui -> service -> core
    #
    # Reversed:
    # core -> service -> ui -> dashboard
    #
    # This lets us traverse every module that depends
    # directly or indirectly on the selected module.

    reversed_graph = graph.reverse(copy=False)

    distances = dict(
        nx.single_source_shortest_path_length(
            reversed_graph,
            module_name,
        )
    )

    # Exclude the selected module itself.
    distances.pop(module_name, None)

    # -----------------------------------------------------
    # 4. CLASSIFY DIRECT AND TRANSITIVE DEPENDENTS
    # -----------------------------------------------------

    direct_modules = []

    transitive_modules = []

    for affected_name, distance in distances.items():

        if distance == 1:
            direct_modules.append(affected_name)

        elif distance > 1:
            transitive_modules.append(affected_name)

    # -----------------------------------------------------
    # 5. CREATE IMPACT RANKING
    # -----------------------------------------------------

    # Ranking order:
    # 1. Direct dependents before transitive dependents.
    # 2. Higher betweenness centrality.
    # 3. Higher fan-in.
    # 4. Alphabetical order for deterministic results.

    ordered_modules = sorted(
        distances.keys(),
        key=lambda name: (
            distances[name],
            -node_information[name].betweenness_centrality,
            -node_information[name].fan_in,
            name,
        ),
    )

    # -----------------------------------------------------
    # 6. BUILD DETAILED IMPACT RECORDS
    # -----------------------------------------------------

    affected_modules = []

    for rank, affected_name in enumerate(
        ordered_modules,
        start=1,
    ):

        node = node_information[affected_name]

        distance = distances[affected_name]

        affected_modules.append(
            ImpactedModule(
                module_name=affected_name,

                path=node.path,

                relationship=(
                    "direct"
                    if distance == 1
                    else "transitive"
                ),

                dependency_distance=distance,

                priority_rank=rank,

                fan_in=node.fan_in,

                fan_out=node.fan_out,

                betweenness_centrality=(
                    node.betweenness_centrality
                ),

                is_in_cycle=node.is_in_cycle,
            )
        )

    # -----------------------------------------------------
    # 7. CALCULATE BLAST RADIUS
    # -----------------------------------------------------

    total_modules = graph.number_of_nodes()

    total_affected = len(affected_modules)

    possible_affected_modules = max(
        0,
        total_modules - 1,
    )

    blast_radius_percentage = (
        round(
            (
                total_affected
                / possible_affected_modules
            ) * 100,
            2,
        )
        if possible_affected_modules > 0
        else 0.0
    )

    # -----------------------------------------------------
    # 8. IDENTIFY CIRCULAR DEPENDENCY INVOLVEMENT
    # -----------------------------------------------------

    related_circular_component = ()

    for component in graph_analysis.circular_components:

        if module_name in component:

            related_circular_component = component
            break

    # -----------------------------------------------------
    # 9. RETURN COMPLETE RESULT
    # -----------------------------------------------------

    return ChangeImpactAnalysis(
        selected_module=module_name,

        total_modules=total_modules,

        direct_dependents=len(direct_modules),

        transitive_dependents=len(transitive_modules),

        total_affected_modules=total_affected,

        blast_radius_percentage=blast_radius_percentage,

        selected_module_in_cycle=(
            selected_node.is_in_cycle
        ),

        related_circular_component=(
            related_circular_component
        ),

        affected_modules=tuple(affected_modules),
    )
