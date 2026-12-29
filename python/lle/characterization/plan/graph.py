"""Compatibility layer for LLE plan replay on marlcoop graphs."""

from __future__ import annotations

from collections.abc import Iterable

from marlcoop import TCG
from marlcoop import Help as DependencyEdge
from marlcoop.graph import AgentVertex, TimeLayer

from lle.world import Action, World

from .types import Plan

__all__ = ["AgentVertex", "DependencyEdge", "TemporalCooperationGraph", "TimeLayer"]


class TemporalCooperationGraph(TCG):
    def __init__(self, edges: Iterable[DependencyEdge], *, n_agents: int | None = None):
        edges = tuple(edges)
        if n_agents is None:
            n_agents = max((max(e.helper, e.beneficiary) for e in edges), default=0) + 1
        super().__init__(n_agents, edges)
        # LLE historically exposes only agents involved in help as vertices.
        # Keep the full team size for predicates such as fully coupled.
        active = {i for e in self.edges for i in (e.helper, e.beneficiary)}
        self.vertices = {i: v for i, v in self.vertices.items() if i in active}

    @staticmethod
    def from_plan(plan: Plan, world: World, *, reset: bool = True):
        """
        Build a temporal dependency graph by replaying `plan` on the `world`.

        ## Parameters
        - `plan`: The sequence of joint actions to replay. Each element is either a single
            `Action` (for a single-agent world) or a sequence of one `Action` per agent.
        - `world`: The world to analyse. It **is** mutated (reset).
        - `reset`: Whether to reset the copied world before replaying. Keep the default unless the
            trajectory is meant to continue from the world's current state.
        """
        from .analyser import detect_dependencies, detect_lift_help

        if reset:
            world.reset()
        edges = [DependencyEdge(helper, beneficiary, 0) for helper, beneficiary in detect_dependencies(world)]
        lever_owners = {}
        for t, joint_action in enumerate(plan, start=1):
            events = world.step(joint_action)
            if isinstance(joint_action, Action):
                joint_action = [joint_action]
            for helper, beneficiary in detect_dependencies(world) | detect_lift_help(world, joint_action, events, lever_owners):
                edges.append(DependencyEdge(helper, beneficiary, t))
        return TemporalCooperationGraph(edges, n_agents=world.n_agents)

    def profile(self):
        """Summarise the graph into a `TrajectoryProfile`."""
        from .profile import PlanProfile

        return PlanProfile(self)

    @staticmethod
    def empty():
        return TemporalCooperationGraph([])
