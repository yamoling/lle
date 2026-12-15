"""Check independent crossing minima against every winning trajectory of tiny worlds."""

import pickle
from collections.abc import Iterator
from itertools import groupby, pairwise, product

import lle
import pytest
from lle import World, WorldState
from lle.env.required_lasers import _BeamProgress
from lle.solver import Crossing, Solver
from lle.tiles import LaserSource

from .test_boxes_cooperation import BOX_PROTECTED, OWNER_PROTECTED

# Only one of the two exits is across the box-protected beam. Either agent can take it.
INTERCHANGEABLE = """
@   @  X  @
L0E #  .  .
@   S0 S1 X
"""

# Agent 1 must spend two steps on the beam. A box protects it for only one of
# those steps, so both traversals still require cooperation.
BOX_THEN_OWNER = """
@   @ S0 @  @
@   @ .  @  X
L0E X #  .  .
@   @ V  S1 @
"""
OWNER_THEN_BOX = """
@   @  @ S2 @  @
@   @  @ .  @  @
@   @  X #  @  X
L0E S0 . .  .  .
@   .  @ @  S1 @
@   X  @ @  @  @
"""

# The only possible action immediately lifts the agent onto the exit on the upper floor.
# There is no plan that finishes at a later horizon.
FORCED_FINISH = '''
world_string = """
L0E X   .
;
@   TU0 @
"""
levers = [{ group_id = 0, position = { i = 0, j = 2, k = 1 }, on = true }]
[[agents]]
starts = [{ i = 0, j = 1, k = 0 }]
'''

START_ON_GEM = """
world_string = "G X"
[[agents]]
starts = [{ i = 0, j = 0, k = 0 }]
"""

GEM_RETURN = "X L0S @\nS0 . G"
DETOUR = "S0 . . .\nL0E . @ .\nX . . ."
MODES: tuple[Crossing, ...] = ("entry", "traversal", "cooperative")


def winning_traces(world: World, steps: int, collect_gems: bool) -> Iterator[list[WorldState]]:
    """Stop at the first terminal state and keep all histories, including waits."""
    state = world.get_state()
    if not all(state.agents_alive):
        return
    if all(agent.has_arrived for agent in world.agents):
        if not collect_gems or all(state.gems_collected):
            yield [state]
        return
    if steps:
        for actions in product(*world.available_actions()):
            world.step(actions)
            for suffix in winning_traces(world, steps - 1, collect_gems):
                yield [state, *suffix]
            world.set_state(state)


def count_events(world: World, source: LaserSource, agent: int, trace: list[WorldState]):
    """Inspect maximal runs of beam occupancy in the complete replay."""
    axis = 0 if source.direction.is_horizontal else 1
    cells = {tile.pos for tile in world.lasers if tile.laser_id == source.laser_id}
    positions = [state.agents_positions[agent] for state in trace]
    entries = traversals = cooperative = 0
    for on_beam, run in groupby(range(len(trace)), key=lambda t: positions[t] in cells):
        if not on_beam:
            continue
        times = list(run)
        if times[0] == 0:
            continue
        entries += 1
        if times[-1] == len(trace) - 1:
            continue
        before, after = positions[times[0] - 1], positions[times[-1] + 1]
        if before[2] != source.pos[2] or after[2] != source.pos[2]:
            continue
        if (before[axis] - source.pos[axis]) * (after[axis] - source.pos[axis]) >= 0:
            continue
        traversals += 1
        if world.agent_colours[agent] == source.colour:
            continue
        for t in times:
            boxes = [p for p, present in zip(trace[t].boxes_positions, trace[t].boxes_present) if present]
            # Along this beam, distance from the source determines upstream order.
            along = 1 - axis
            if not any(p in cells and abs(p[along] - source.pos[along]) < abs(positions[t][along] - source.pos[along]) for p in boxes):
                cooperative += 1
                break
    return entries, traversals, cooperative


@pytest.mark.parametrize(
    "layout, horizon, gems",
    [
        pytest.param("S0 X", 1, False, id="no-lasers"),
        pytest.param("@ S0 X\nL0E . .\n@ X @", 3, False, id="full-beam-but-near-exit"),
        pytest.param("@ @ L0S @ @ @\nL0E S0 . . . L0W\n@ @ @ X @ @", 3, False, id="triple-intersection"),
        pytest.param(START_ON_GEM, 1, True, id="gem-at-start"),
        pytest.param("S0 X", 0, False, id="zero-horizon"),
        pytest.param("L0E @\nS0 X", 1, False, id="empty-beam"),
        pytest.param("@ @ X\nL2E # .\n@ @ S0", 3, False, id="ownerless-beam"),
        pytest.param("@ @ X\nL2E . .\n@ @ S0", 3, False, id="unsurvivable-beam"),
        pytest.param("L0E S0 X", 2, False, id="start-on-beam"),
        pytest.param("L0E X\n@ S0", 2, False, id="finish-on-beam"),
        pytest.param("@ X @ @\nL0E . . .\n@ @ @ S0", 5, False, id="along-beam"),
        pytest.param("@ L0S X\nL0E . .\n@ S0 @", 4, False, id="same-colour-intersection"),
        pytest.param("L0E G .\n@ S0 X", 3, True, id="same-side-return"),
        pytest.param(GEM_RETURN, 6, True, id="two-traversals"),
        pytest.param(GEM_RETURN, 4, True, id="gem-out-of-reach"),
        pytest.param(OWNER_PROTECTED, 3, False, id="owner-blocks"),
        pytest.param(BOX_PROTECTED, 3, False, id="box-blocks"),
        pytest.param(BOX_THEN_OWNER, 3, False, id="box-then-owner"),
        pytest.param(OWNER_THEN_BOX, 3, False, id="owner-then-box"),
        pytest.param(INTERCHANGEABLE, 4, False, id="interchangeable"),
        pytest.param(FORCED_FINISH, 3, False, id="early-forced-finish"),
    ],
)
def test_all_modes_match_world_replay(layout: str, horizon: int, gems: bool):
    world = World(layout)
    solver = Solver(world, horizon)
    agents = range(world.n_agents)
    sources = world.laser_sources
    wins = []
    for trace in winning_traces(world, horizon, gems):
        counts = {(a, s.laser_id): count_events(world, s, a, trace) for s in sources for a in agents}
        wins.append(counts)
        # Compare the online reward tracker with the independent whole-trace reference.
        # Non-binding quotas ensure extra crossings beyond the minima are also tested.
        for source in sources:
            progress = _BeamProgress(world, source, [horizon] * world.n_agents, horizon * world.n_agents)
            for index, mode in enumerate(MODES):
                progress.reset()
                for before, after in pairwise(trace):
                    boxes = {p for p, present in zip(after.boxes_positions, after.boxes_present) if present}
                    progress.advance(mode, before.agents_positions, after.agents_positions, boxes)
                assert progress.completed == [counts[a, source.laser_id][index] for a in agents]
    for index, mode in enumerate(MODES):
        result = solver.required_crossings(crossing=mode, collect_gems=gems)
        if not wins:
            assert result is None
            continue
        assert result is not None
        individual = {pair: min(win[pair][index] for win in wins) for pair in wins[0]}
        team = {s.laser_id: min(sum(win[a, s.laser_id][index] for a in agents) for win in wins) for s in sources}
        assert result.minimum_crossings_per_agent == individual
        assert result.minimum_crossings == team
        assert result.required_agent_laser_pairs == {pair for pair, n in individual.items() if n}
        assert result.required_lasers == {laser for laser, n in team.items() if n}


def test_team_minimum_can_exceed_sum_of_individual_minima():
    result = lle.required_crossings(World(INTERCHANGEABLE), 4)
    assert result is not None
    assert result.minimum_crossings_per_agent == {(0, 0): 0, (1, 0): 0}
    assert result.minimum_crossings == {0: 1}


def test_disabled_source_is_safe_and_has_no_obligation():
    world = World("@ @ X\nL2E . .\n@ @ S0")
    assert lle.solve(world, 2) is None
    world.laser_sources[0].disable()
    world.reset()
    assert lle.solve(world, 2) is not None
    assert lle.characterize(world, 2).is_independent()
    result = lle.required_crossings(world, 2)
    assert result is not None
    assert result.minimum_crossings == {0: 0}
    assert result.minimum_crossings_per_agent == {(0, 0): 0}


def test_disabling_the_only_barrier_removes_the_need_for_cooperation():
    world = World(OWNER_PROTECTED)
    assert lle.is_cooperative(world, 2)
    world.laser_sources[0].disable()
    assert lle.solve(world, 2, mode="no-cooperation") is not None
    assert not lle.is_cooperative(world, 2)


def test_required_crossings_pickle_round_trip():
    original = lle.required_crossings(World(INTERCHANGEABLE), 4)
    assert original is not None
    restored = pickle.loads(pickle.dumps(original))
    assert restored == original
    assert restored.required_lasers == {0}
    assert restored.minimum_crossings_per_agent == {(0, 0): 0, (1, 0): 0}


def test_invalid_crossing_mode():
    with pytest.raises(ValueError):
        lle.required_crossings(World("S0 X"), 2, crossing="invalid")  # type: ignore[arg-type]


def test_longer_detour_can_avoid_the_beam():
    world = World(DETOUR)
    short = lle.required_crossings(world, 7)
    long = lle.required_crossings(world, 8)
    assert short is not None and short.required_lasers == {0}
    assert long is not None and long.required_lasers == set()


def test_reuse_across_objectives_and_standard_solving():
    solver = Solver(World(GEM_RETURN), 6)
    for gems, expected in [(True, 2), (False, 0), (True, 2)]:
        result = solver.required_crossings(collect_gems=gems)
        assert result is not None and result.minimum_crossings == {0: expected}
        plan = solver.find_shortest(collect_gems=gems)
        assert plan is not None and len(plan) == (5 if gems else 1)


def test_default_crossing_ignores_a_visit_ending_on_the_beam():
    from lle.solver.clauses import Solver as RustSolver

    world = World("S0 @\nX L0W")
    for result in (lle.required_crossings(world, 1), Solver(world, 1).required_crossings(), RustSolver(world, 1).required_crossings()):
        assert result is not None and result.minimum_crossings == {0: 0}
    entries = lle.required_crossings(world, 1, crossing="entry")
    assert entries is not None and entries.minimum_crossings == {0: 1}


def test_documented_level_six_minima():
    solver = Solver(World.level(6), 30)
    exits = solver.required_crossings()
    gems = solver.required_crossings(collect_gems=True)
    assisted = solver.required_crossings(crossing="cooperative", collect_gems=True)
    assert exits is not None and exits.minimum_crossings == {0: 0, 1: 4, 2: 4}
    assert gems is not None and gems.minimum_crossings == {0: 2, 1: 4, 2: 4}
    assert gems.required_lasers == {0, 1, 2}
    assert gems.minimum_crossings_per_agent[2, 0] == 2
    assert assisted is not None and assisted.minimum_crossings == {0: 0, 1: 3, 2: 3}
