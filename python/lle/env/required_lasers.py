"""Potential-based shaping from the discrete solver's minimum crossing counts."""

from collections.abc import Sequence

import numpy as np

from ..solver import Crossing, RequiredCrossings
from ..tiles import LaserSource
from ..types import Position
from ..world import World, WorldEvent
from .extras_generators import ExtraGenerator
from .reward_strategy import RewardStrategy
from .utils import get_lasers_of


class _BeamProgress:
    """Track one source independently, even where beams intersect."""

    def __init__(self, world: World, source: LaserSource, required: list[int], team_minimum: int):
        self.laser_id = source.laser_id
        self.required = required
        self.shared = team_minimum - sum(required)
        self.owner = next((a for a, colour in enumerate(world.agent_colours) if colour == source.colour), None)
        self.axis = 0 if source.direction.is_horizontal else 1
        di, dj = source.direction.delta
        # A smaller projection lies upstream for either sign of the beam direction.
        self.beam = {tile.pos: di * tile.pos[0] + dj * tile.pos[1] for tile in get_lasers_of(world, source)}

    def reset(self):
        self.completed = [0] * len(self.required)
        self.shared_completed = 0
        self.entered_from = [0] * len(self.required)
        self.helped = [False] * len(self.required)

    def _record(self, agent: int):
        # Each crossing fills at most one slot. Only surplus events count towards the shared quota.
        if self.completed[agent] < self.required[agent]:
            self.completed[agent] += 1
        elif self.shared_completed < self.shared:
            self.shared_completed += 1

    def _side(self, outside: Position, inside: Position):
        if outside[2] != inside[2]:
            return 0
        return outside[self.axis] - inside[self.axis]

    def advance(self, crossing: Crossing, previous: Sequence[Position], current: Sequence[Position], boxes: set[Position]):
        for a, (old, new) in enumerate(zip(previous, current)):
            if new in self.beam:
                if old not in self.beam:
                    if crossing == "entry":
                        self._record(a)
                        continue
                    self.entered_from[a] = self._side(old, new)
                if crossing == "cooperative" and a != self.owner and self.owner is not None:
                    # An upstream box makes the owner's presence unnecessary.
                    self.helped[a] |= not any(box in self.beam and self.beam[box] < self.beam[new] for box in boxes)
            elif old in self.beam and crossing != "entry":
                if self.entered_from[a] * self._side(new, old) < 0 and (crossing == "traversal" or self.helped[a]):
                    self._record(a)
                self.entered_from[a] = 0
                self.helped[a] = False

    def remaining(self):
        return sum(self.required) - sum(self.completed) + self.shared - self.shared_completed


class RequiredLaserReward(RewardStrategy):
    """Use the negative value of the outstanding quotas as the potential.

    Terminal potential is zero on both success and death. The history is reset when an episode
    starts or a world state is restored, since a WorldState carries no crossing history.
    """

    def __init__(
        self,
        strategy: RewardStrategy,
        world: World,
        gamma: float,
        reward_value: float,
        crossing: Crossing,
        requirements: RequiredCrossings,
    ):
        objectives = list(strategy.objectives)
        if len(objectives) > 1:
            objectives.append("PBRS")
        super().__init__(strategy.n_agents, objectives)
        self.strategy = strategy
        self.world = world
        self.gamma = gamma
        self.reward_value = reward_value
        self.crossing: Crossing = crossing
        team = requirements.minimum_crossings
        individual = requirements.minimum_crossings_per_agent
        self.beams: list[_BeamProgress] = []
        for source in world.laser_sources:
            if team[source.laser_id]:
                required = [individual[a, source.laser_id] for a in range(world.n_agents)]
                self.beams.append(_BeamProgress(world, source, required, team[source.laser_id]))
        self.reset()

    def reset(self):
        super().reset()
        self.strategy.reset()
        for beam in self.beams:
            beam.reset()
        self._previous = self.world.agents_positions
        self._potential = self.compute_potential()

    def compute_potential(self):
        if self.n_deads or self.n_arrived == self.n_agents:
            return 0.0
        return -self.reward_value * sum(beam.remaining() for beam in self.beams)

    def compute_reward(self, events: Sequence[WorldEvent]):
        reward = self.strategy.compute_reward(events)
        self.n_arrived, self.n_deads = self.strategy.n_arrived, self.strategy.n_deads
        current = self.world.agents_positions
        boxes: set[Position] = set()
        if self.crossing == "cooperative" and self.world.n_boxes:
            state = self.world.get_state()
            boxes = {p for p, present in zip(state.boxes_positions, state.boxes_present) if present}
        if not self.n_deads:
            for beam in self.beams:
                beam.advance(self.crossing, self._previous, current, boxes)
        self._previous = current
        potential = self.compute_potential()
        shaping = self.gamma * potential - self._potential
        self._potential = potential
        if self.n_objectives == 1:
            reward[0] += shaping
            return reward
        return np.concatenate((reward, [shaping]), dtype=np.float32)


class RequiredLaserExtras(ExtraGenerator):
    """Read progress directly from the reward strategy, without advancing it on observation."""

    def __init__(self, reward: RequiredLaserReward, joint: bool):
        self.n_agents = reward.n_agents
        self.beams = reward.beams
        self.shared = [beam for beam in self.beams if beam.shared]
        self.joint = joint
        meanings = [f"Source {beam.laser_id} individual progress" for beam in self.beams]
        if joint:
            meanings = [f"Agent {agent} - {meaning}" for agent in range(self.n_agents) for meaning in meanings]
        meanings.extend(f"Source {beam.laser_id} shared progress" for beam in self.shared)
        super().__init__(len(meanings), meanings)

    def compute(self):
        individual = np.array(
            [[beam.completed[a] / max(1, beam.required[a]) for beam in self.beams] for a in range(self.n_agents)],
            dtype=np.float32,
        )
        if self.joint:
            individual = np.tile(individual.ravel(), (self.n_agents, 1))
        if not self.shared:
            return individual
        shared = [beam.shared_completed / beam.shared for beam in self.shared]
        return np.concatenate((individual, np.tile(shared, (self.n_agents, 1))), axis=1, dtype=np.float32)
