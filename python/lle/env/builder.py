from collections.abc import Sequence
from typing import Literal

from .. import tiles
from ..observations import ObservationType, ObservationTypeLiteral
from ..solver import Crossing, required_crossings
from ..types import Position
from ..world import World
from .env import LLE
from .extras_generators import ExtraGenerator, LaserSubgoal, MultiGenerator, NoExtras
from .required_lasers import RequiredLaserExtras, RequiredLaserReward
from .reward_strategy import MultiObjective, PotentialShapedLLE, SingleObjective


class Builder:
    """Configure and build an `LLE` environment from a `World`.

    Start from `lle.level(...)`, `lle.from_str(...)`, or `lle.from_file(...)`
    and chain builder methods before calling `build()`.
    """

    def __init__(self, world: World):
        self._world = world
        self._obs_type = ObservationType.LAYERED
        self._state_type = ObservationType.STATE
        self._death_strategy: Literal["end", "respawn"] = "end"
        self._walkable_lasers = True
        self._env_name = "LLE"
        self._reward_strategy = SingleObjective(world.n_agents)
        self._extras_generator = NoExtras(world.n_agents)
        self._randomize_lasers = False

    def obs_type(self, obs_type: ObservationTypeLiteral | ObservationType):
        """
        Set the observation type of the environment (set to ObservationType.LAYERED by default).
        """
        if isinstance(obs_type, str):
            obs_type = ObservationType.from_str(obs_type)
        self._obs_type = obs_type
        return self

    def state_type(self, state_type: ObservationTypeLiteral | ObservationType):
        """
        Set the state type of the environment (set to ObservationType.STATE by default).
        """
        if isinstance(state_type, str):
            state_type = ObservationType.from_str(state_type)
        self._state_type = state_type
        return self

    def walkable_lasers(self, walkable_lasers: bool):
        """
        Set wheter the agents can walk on active laser of different color
        Agent can still die if standing on a disabled laser tile that is reactivated
        """
        self._walkable_lasers = walkable_lasers
        return self

    def death_strategy(self, death_strategy: Literal["respawn", "end"]):
        """Set the behaviour of the agents when they die (end the episode by default)."""
        self._death_strategy = death_strategy
        return self

    def name(self, name: str):
        """Set the name of the environment."""
        self._env_name = name
        return self

    def multi_objective(self):
        match self._reward_strategy:
            case MultiObjective():
                return self
            case PotentialShapedLLE() | RequiredLaserReward():
                if isinstance(self._reward_strategy.strategy, MultiObjective):
                    return self
                raise ValueError("Cannot set multi-objective after setting a reward shaping strategy. Call `multi_objective()` first.")
        self._reward_strategy = MultiObjective(self._world.n_agents)
        self._env_name = f"{self._env_name}-MO"
        return self

    def pbrs(
        self,
        gamma: float = 0.99,
        reward_value: float = 0.5,
        lasers_to_reward: Sequence[tiles.LaserSource | Position] | Literal["required"] | None = None,
        with_extras: bool | Literal["individual", "joint"] = True,
        *,
        t_max: int | None = None,
        collect_gems: bool = False,
        crossing: Crossing = "traversal",
    ):
        """
        Add Potential-Based Reward Shaping such that crossing the given lasers (all by default) gives a reward.

        `with_extras` controls the laser subgoal extras:
        - `True` or `"individual"`: each agent receives whether it has crossed each laser (size `n_lasers`).
        - `"joint"`: each agent receives the flattened `(n_agents, n_lasers)` matrix of every agent's progress
          (size `n_agents * n_lasers`, row-major, agent by agent).
        - `False`: no extras.

        Set `lasers_to_reward="required"` and supply `t_max` to shape only the crossings
        required by every winning plan within that horizon. The analysis runs once on a fixed
        layout. It does not impose a time limit on the environment. Use `collect_gems=True`
        to require all gems in the analysis. `crossing` selects beam entry (`"entry"`),
        side-to-side traversal (`"traversal"`, the default) or assisted traversal (`"cooperative"`).

        Required mode uses the negative value of the remaining crossings as its potential,
        zero at termination. Extras are fractions of individual quotas fulfilled, zero where
        an agent has no quota, followed by shared progress for sources with a team remainder.
        Joint mode flattens the individual rows before appending shared progress once.
        The potential depends on crossing history. Extras omit the entry side and help
        received during an unfinished traversal. With extras disabled, progress is hidden too.

        Raises `ValueError` if required mode has no winning plan, no horizon, or random
        starts or laser colours. The three keyword-only options apply only to required mode.
        """
        if with_extras not in (True, False, "individual", "joint"):
            raise ValueError(f"Invalid value for with_extras: {with_extras!r}")
        adding_required = isinstance(lasers_to_reward, str)
        if self._uses_required_shaping or (adding_required and isinstance(self._reward_strategy, PotentialShapedLLE)):
            raise ValueError("Required laser shaping cannot be combined with another shaping strategy.")
        if adding_required:
            if lasers_to_reward != "required":
                raise ValueError(f"Invalid laser selection: {lasers_to_reward!r}")
            if t_max is None:
                raise ValueError("Required laser shaping needs an explicit t_max.")
            if self._randomize_lasers or any(len(starts) > 1 for starts in self._world.random_start_pos):
                raise ValueError("Required laser shaping does not support random starts or random laser colours.")
            requirements = required_crossings(self._world, t_max, collect_gems=collect_gems, crossing=crossing)
            if requirements is None:
                raise ValueError(f"No winning plan within t_max={t_max} for the selected objective.")
            reward = RequiredLaserReward(self._reward_strategy, self._world, gamma, reward_value, crossing, requirements)
            if with_extras:
                self.add_extras(RequiredLaserExtras(reward, joint=with_extras == "joint"))
            self._env_name = f"{self._env_name}-RequiredPBRS"
            self._reward_strategy = reward
            return self
        if t_max is not None or collect_gems or crossing != "traversal":
            raise ValueError('t_max, collect_gems and crossing require lasers_to_reward="required".')
        if lasers_to_reward is None:
            sources = self._world.laser_sources
        else:
            sources = []
            for source in lasers_to_reward:
                match source:
                    case tuple() as pos:
                        sources.append(self._world.source_at(pos))
                    case tiles.LaserSource():
                        sources.append(source)
                    case other:
                        raise ValueError(f"Invalid laser source: {other}")
        if with_extras:
            self.add_extras(LaserSubgoal(self._world, sources, joint=with_extras == "joint"))
        self._env_name = f"{self._env_name}-PBRS"
        self._reward_strategy = PotentialShapedLLE(
            self._reward_strategy,
            self._world,
            gamma,
            reward_value,
            sources,
        )
        return self

    @property
    def _uses_required_shaping(self):
        return isinstance(self._reward_strategy, RequiredLaserReward)

    def randomize_lasers(self):
        """Randomize the colour of the lasers at each reset."""
        if self._uses_required_shaping:
            raise ValueError("Required laser shaping does not support random laser colours.")
        self._randomize_lasers = True
        return self

    def add_extras(self, *extras: Literal["laser_subgoal"] | ExtraGenerator):
        """
        Add extra information to the observation.
        """
        if len(extras) == 0:
            return self

        match self._extras_generator:
            case NoExtras():
                all_extras = list[ExtraGenerator]()
            case MultiGenerator():
                all_extras = self._extras_generator.generators
            case ExtraGenerator() as other:
                all_extras = [other]

        for extra_type in extras:
            match extra_type:
                case NoExtras():
                    pass
                case ExtraGenerator():
                    all_extras.append(extra_type)
                case "laser_subgoal":
                    all_extras.append(LaserSubgoal(self._world))
                case other:
                    raise ValueError(f"Invalid extra type: {other}")
        if len(all_extras) == 1:
            self._extras_generator = all_extras[0]
        else:
            self._extras_generator = MultiGenerator(*all_extras)
        return self

    def build(self) -> LLE:
        env = LLE(
            world=self._world,
            obs_type=self._obs_type,
            state_type=self._state_type,
            death_strategy=self._death_strategy,
            walkable_lasers=self._walkable_lasers,
            name=self._env_name,
            reward_strategy=self._reward_strategy,
            extras_generator=self._extras_generator,
            randomize_lasers=self._randomize_lasers,
        )
        return env

    def builder(self):
        import marlenv

        env = self.build()
        return marlenv.Builder(env)
