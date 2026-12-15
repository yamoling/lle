"""Required-crossing shaping, from the public builder through observation extras."""

import copy

import lle
import numpy as np
import pytest
from lle import Action, WorldState
from lle.solver import Crossing

S, N, E, W, WAIT = (action.value for action in (Action.SOUTH, Action.NORTH, Action.EAST, Action.WEST, Action.STAY))

BARRIER = """
@  S0 S1
L0E .  .
@   .  .
@   X  X
"""

RETURN = """
.  S0 X
.  L0W @
G  @  @
"""


def test_required_entries_use_counts_and_stop_at_quota():
    env = lle.from_str(RETURN).pbrs(lasers_to_reward="required", t_max=8, collect_gems=True, gamma=1, crossing="entry").build()
    obs, _ = env.reset()
    np.testing.assert_array_equal(obs.extras, [[0]])
    rewards = []
    progress = []
    for action in [W, S, WAIT, S, N, S, N, N]:
        step = env.step([action])
        rewards.append(step.reward.item())
        progress.append(step.obs.extras.item())
    assert rewards == [0, 0.5, 0, 1, 0.5, 0, 0, 0]
    assert progress == [0, 0.5, 0.5, 0.5, 1, 1, 1, 1]
    obs, _ = env.reset()
    np.testing.assert_array_equal(obs.extras, [[0]])


@pytest.mark.parametrize(("crossing", "expected"), [("entry", [1, 1]), ("traversal", [1, 1]), ("cooperative", [0, 1])])
def test_modes_wait_reverse_and_cross(crossing: Crossing, expected: list[int]):
    env = lle.from_str(BARRIER).pbrs(lasers_to_reward="required", t_max=8, gamma=1, crossing=crossing, with_extras="joint").build()
    env.reset()
    rewards = [env.step([a, a]).reward.item() for a in [S, WAIT, N, S, WAIT, S]]
    value = sum(expected) * 0.5
    assert rewards == ([value, 0, 0, 0, 0, 0] if crossing == "entry" else [0, 0, 0, 0, 0, value])
    np.testing.assert_array_equal(env.get_observation().extras, [expected, expected])
    assert env.step([S, S]).reward.item() == 3


def test_default_shaping_requires_leaving_on_the_opposite_side():
    env = lle.from_str(BARRIER).pbrs(lasers_to_reward="required", t_max=5, gamma=1).build()
    env.reset()
    assert [env.step([a, a]).reward.item() for a in (S, N, S, S)] == [0, 0, 0, 1]


def test_individual_credit_cannot_be_filled_by_the_wrong_agent():
    env = lle.from_str(BARRIER).pbrs(lasers_to_reward="required", t_max=8, gamma=1, crossing="entry").build()
    env.reset()
    assert env.step([S, WAIT]).reward.item() == 0.5
    env.step([N, WAIT])
    step = env.step([S, WAIT])
    assert step.reward.item() == 0
    np.testing.assert_array_equal(step.obs.extras, [[1], [0]])
    assert env.step([WAIT, S]).reward.item() == 0.5


def test_cooperative_progress_ignores_box_protected_traversals():
    # A three-step win requires cooperation. Take a longer detour behind the box
    # before completing a second traversal with the owner's help.
    layout = """
    @   S0 S1 . .
    L0E .  .  # .
    @   .  .  . .
    @   X  X  @ @
    """
    env = lle.from_str(layout).pbrs(lasers_to_reward="required", t_max=3, gamma=1, crossing="cooperative").build()
    env.reset()
    for action in [E, E, S, S, W, W]:
        assert env.step([WAIT, action]).reward.item() == 0
    np.testing.assert_array_equal(env.get_observation().extras, [[0], [0]])
    assert env.step([S, N]).reward.item() == 0
    assert env.step([WAIT, N]).reward.item() == 0.5


def test_team_quota_counts_only_entries_in_excess_of_personal_quotas():
    # The gem collector must enter twice. Agent 0 can also stay on the beam to let agent 1 fetch it.
    layout = """
    @  X  X
    @  S0 S1
    L0E .  .
    @   G  .
    """
    env = lle.from_str(layout).pbrs(lasers_to_reward="required", t_max=10, gamma=1, collect_gems=True, crossing="entry").build()
    env.reset()
    first = env.step([S, WAIT])
    np.testing.assert_array_equal(first.obs.extras, [[1, 0], [0, 0]])
    assert first.reward.item() == 0.5
    assert env.step([S, WAIT]).reward.item() == 1
    second = env.step([N, WAIT])
    np.testing.assert_array_equal(second.obs.extras, [[1, 1], [0, 1]])
    assert second.reward.item() == 0.5


def test_discounted_shaping_telescopes_even_on_death():
    env = lle.from_str(BARRIER).multi_objective().pbrs(lasers_to_reward="required", t_max=3, gamma=0.8, with_extras=False).build()
    env.reset()
    assert env.extras_shape == (0,)
    wait = env.step([WAIT, WAIT])
    death = env.step([WAIT, S])
    assert death.done
    assert death.reward[:4].tolist() == [0, 0, -1, 0]
    assert wait.reward[-1] == pytest.approx(0.2)
    assert wait.reward[-1] + 0.8 * death.reward[-1] == pytest.approx(1)


def test_required_shaping_copy_and_restore_use_their_own_history():
    env = lle.from_str(BARRIER).pbrs(lasers_to_reward="required", t_max=6, crossing="traversal", gamma=1).build()
    env.reset()
    env.step([S, S])
    clone = copy.deepcopy(env)
    assert clone.step([S, S]).reward.item() == 1
    np.testing.assert_array_equal(env.get_observation().extras, [[0], [0]])
    env.set_state(WorldState([(2, 1), (2, 2)], []))
    np.testing.assert_array_equal(env.get_observation().extras, [[0], [0]])
    assert env.step([N, N]).reward.item() == 0
    assert env.step([N, N]).reward.item() == 1


def test_optional_beams_are_ignored():
    env = lle.from_str(RETURN).pbrs(lasers_to_reward="required", t_max=8).build()
    env.reset()
    assert env.extras_shape == (0,)


def test_required_configuration_errors():
    with pytest.raises(ValueError, match="t_max"):
        lle.from_str(BARRIER).pbrs(lasers_to_reward="required")
    with pytest.raises(ValueError, match="winning"):
        lle.from_str(BARRIER).pbrs(lasers_to_reward="required", t_max=1)
    with pytest.raises(ValueError, match="random"):
        lle.from_str(BARRIER).randomize_lasers().pbrs(lasers_to_reward="required", t_max=4)
    with pytest.raises(ValueError, match="random"):
        lle.from_str(BARRIER).pbrs(lasers_to_reward="required", t_max=4).randomize_lasers()
    with pytest.raises(ValueError, match="multi-objective"):
        lle.from_str(BARRIER).pbrs(lasers_to_reward="required", t_max=4).multi_objective()
    with pytest.raises(ValueError, match="random"):
        lle.from_str("""
        width = 3
        height = 1
        exits = [{ i = 0, j = 2 }]
        [[agents]]
        start_positions = [{}]
        """).pbrs(lasers_to_reward="required", t_max=3)


@pytest.mark.parametrize(("mode", "rewards"), [("entry", [0.5, 0, 2]), ("traversal", [0, 0.5, 2])])
def test_three_beams_at_one_cell(mode: Crossing, rewards: list[float]):
    # Crossing the vertical beam while following both horizontal beams.
    layout = "@ @ L0S @ @ @\nL0E S0 . . . L0W\n@ @ @ X @ @"
    env = lle.from_str(layout).pbrs(lasers_to_reward="required", t_max=3, gamma=1, crossing=mode).build()
    env.reset()
    steps = [env.step([a]) for a in (E, E, S)]
    assert [step.reward.item() for step in steps] == rewards
    assert [step.obs.extras.item() for step in steps] == [int(mode == "entry"), 1, 1]


def test_plain_pbrs_restore_starts_at_restored_positions():
    env = lle.from_str(BARRIER).pbrs(gamma=1).build()
    env.reset()
    assert env.step([S, S]).reward.item() == 1
    env.set_state(WorldState([(0, 1), (0, 2)], []))
    np.testing.assert_array_equal(env.get_observation().extras, [[0], [0]])
    assert env.step([S, S]).reward.item() == 1
    env.set_state(WorldState([(1, 1), (1, 2)], []))
    np.testing.assert_array_equal(env.get_observation().extras, [[1], [1]])
    assert env.step([WAIT, WAIT]).reward.item() == 0
