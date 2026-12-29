"""LLE dynamics and assistance for marlcoop's shared solver."""

from copy import deepcopy

import marlcoop as coop

from .characterization.plan import TemporalCooperationGraph
from .characterization.plan.types import Plan
from .solver.clauses import ClauseGenerator
from .world import Action, World


class CooperationTask:
    """Certify the sampled start of a fresh world. All agents must exit alive."""

    def __init__(self, world: World, *, collect_gems: bool = False):
        self.world = deepcopy(world)
        self.n_agents = world.n_agents
        self.collect_gems = collect_gems
        self._encoder: ClauseGenerator | None = None

    def analyse(self, plan: Plan):
        actions = getattr(plan, "actions", None)
        if actions is not None:
            plan = [[Action(int(a)) for a in joint] for joint in actions]
        replay = TemporalCooperationGraph.from_plan(plan, deepcopy(self.world), reset=False)
        return coop.TCG(self.n_agents, replay.events)

    def encode(self, model: coop.Model, length: int):
        if self._encoder is None or self._encoder.t_max < length:
            self._encoder = ClauseGenerator(self.world, length)
        gen = self._encoder
        if length < gen.solution_lower_bound:
            model.add_clause([])
            return lambda _: []
        clauses, events = gen.domain_formula(length, self.collect_gems)
        size = gen.n_vars
        offset = model.import_cnf(size, clauses)
        for key, literal in events.items():
            model.help(*key, literal + offset)

        def decode(assignment: coop.Assignment):
            literals = [i if assignment[i + offset] else -i for i in range(1, size + 1)]
            return gen.decode_plan(literals, length)

        return decode


class CooperationSampler:
    """Propose geometrically valid LLE worlds for marlcoop.generate."""

    def __init__(self, *, collect_gems: bool = False, **layout):
        from .generator.generator import WorldGenerator

        self.generator = WorldGenerator(**layout)
        self.collect_gems = collect_gems

    def __call__(self, rng):
        world = self.generator.generate(max_attempts=1000, seed=rng.getrandbits(64))
        if world is None:
            raise RuntimeError("no valid layout in 1000 placement attempts")
        return CooperationTask(world, collect_gems=self.collect_gems)
