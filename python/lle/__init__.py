"""
# Laser Learning Environment

Laser Learning Environment (LLE) is a multi-agent gridworld for cooperative
multi-agent reinforcement learning. Lasers are the central mechanic:
agents die when they enter an active beam unless their colour matches the one
of the laser, in which case they can block the beam and let others pass safely.

![LLE](../../docs/lvl6-annotated.png)

LLE provides two complementary ways to work with a world:
- `World` for low-level control of maps, states, and steps.
- `LLE` for a higher-level MARL environment compatible with the [`marlenv` library](https://github.com/yamoling/multi-agent-rlenv).
- `generate`, `solve`, `is_cooperative`, `is_convergent`, `is_divergent`, and `characterize` for SAT-based world generation and analysis.

## Low-level `World`
Use `World` when you want precise control over a custom map, a saved state, or
individual actions. It is the most direct interface to the environment.


Create a simple world, run a step, then restore the previous state:
```python
from lle import Action, World

level3 = World.level(3)
world = World("S0 . G X")
world.reset()
state = world.get_state()
world.step(Action.EAST)
print(world.agents_positions)  # [(0, 1)]
world.set_state(state)
print(world.exit_pos)          # [(0, 3)]
```

Boxes are movable: walking into one pushes it one cell further, and a box blocks
a laser beam of any colour. A box pushed onto a void tile is destroyed.
```python
from lle import Action, World

world = World("S0 # . X")
world.reset()
world.step([Action.EAST])
print(world.boxes_positions)   # [(0, 2)]
```

A world can have several floors, and every floor has the same size. A map string is written
the way the world is drawn: the top floor comes first, and a line starting with `;` starts the
floor below. In a position `(i, j, k)`, floors are counted from the bottom: `k = 0` is the bottom
floor, i.e. the last one of the map string. Agents change floors with lifts. When an agent takes
the `TRIGGER` action on a button, every lift of the button's group moves the agent standing on it
one floor up (`TU`) or down (`TD`). Lifts and buttons can be restricted to one colour.
```python
from lle import Action, World

world = World('''
X  .   .  .  .
;
S0 TU0 B0 S1 X
''')
world.reset()
world.step([Action.EAST, Action.WEST])     # agent 0 onto the lift, agent 1 onto the button
world.step([Action.STAY, Action.TRIGGER])  # agent 1 presses: agent 0 goes one floor up
print(world.agents_positions)  # [(0, 1, 1), (0, 2, 0)]
```

Two other actuators pulse lifts, and all three can be mixed in one world:
- a **lever** (`H`) is toggled on or off by the `TRIGGER` action. While on, it pulses its group at
  every step, from the very step it is switched on, even once its agent has left;
- a **pressure plate** (`P`) pulses its group at every step an agent stands on it, without any
  `TRIGGER` action.

Like buttons, both can be restricted to one colour. Whether each lever is on is part of the
`WorldState` (`levers_on`). Levers start off, unless a TOML map declares them with `on = true` (see
below); a lift whose group is powered (`Lift.is_powered`) is drawn lit.
```python
from lle import Action, World

world = World('''
X  .   .  .  .
;
S0 TU0 P0 S1 X
''')
world.reset()
world.step([Action.EAST, Action.WEST])  # agent 1 steps on the plate: agent 0 goes one floor up
print(world.agents_positions)  # [(0, 1, 1), (0, 2, 0)]
```

## High-level `LLE`
Use `LLE` when you want a ready-to-use MARL environment with multiple types of observations (partial, full, 1d, 3d, ...).
The usual workflow is `lle.level(...)`, `lle.from_str(...)`, or `lle.from_file(...)`, followed by
builder methods such as `obs_type(...)`, `state_type(...)`, and `build()`.


Build an environment for MARL experiments:
```python
env = lle.level(6).obs_type("layered").build()
observation, state = env.reset()
action = env.sample_action()
step = env.step(action)
print(step.reward)
```

## Solving a world
`lle.solve(world, t_max, path_length="auto")` creates a solver with episode horizon `t_max` and
finds a joint plan of exactly `path_length` steps. When `path_length` is `"auto"` (the default), it
uses `t_max`. This solving is performed via a SAT solver, which supports boxes, lifts, buttons and several floors.
In the other solving modes (e.g. `mode="no-cooperation"`), an agent helps another one by blocking
the beam it stands on, or by pressing a button that lifts it. Pushing a box is never help: an agent
standing on a beam blocked by a box upstream is not helped by the beam's colour agent.
More details about the solver can be found in the `lle.solver` module.

```python
world = lle.World.level(5)
plan = lle.solve(world, 20)
assert plan is not None
world.reset()
for joint_action in plan:
    world.step(joint_action)
```

## Characterizing a world
The cooperation requirements of a world can be characterized by calling `lle.characterize(world, t_max)`,
which returns a `WorldCharacterizer` that can be queried to determine the intrinsic cooperative properties
of the world (i.e. every solution to the world within `t_max` steps has these properties).
Worlds with boxes or lifts cannot be characterized yet.

Helper functions such as `lle.is_cooperative`, `lle.is_interdependent(k)`, `lle.is_convergent(world, k=2)` or `lle.is_divergent(world, k=2)` can also be used. Note that if multiple properties
should be checked, it is more efficient to use `lle.characterize` and query the `WorldCharacterizer` because it
avoids redundant recomputation of the same properties.

```python
specs = lle.characterize(World.level(6), t_max=21)
assert not specs.is_independent()
assert specs.is_cooperative()
assert specs.is_interdependent(2)
assert not lle.is_cooperative(World.level(1))
assert lle.is_cooperative(World.level(3))
assert not lle.is_interdependent(World.level(3), 2, t_max=21)
assert not lle.is_convergent(World.level(3), t_max=21)
assert not lle.is_divergent(World.level(3), t_max=21)
```


## World procedural generation
The `lle.generator` module provides procedural world generation functionalities. The simplest
way to generate a world is by calling `lle.generate(width, height, n_agents).build()`.
`lle.generate(...)` returns a `GeneratorBuilder` that can be chained with parameters to
customize the layout generation. Call `build()` or `take(n)` to generate one or multiple worlds respectively.

```python
gen = lle.generate(width=5, height=5, n_agents=2)
world = gen.build()         # One single world
worlds = list(gen.take(3))  # Three worlds
builder = lle.generate(width=4, height=4, n_agents=2).lasers(1).cooperative().cap(10)
builder = lle.generate(width=4, height=4, n_agents=2).lasers(2).interdependent(2).cap(10)
two_worlds = list(lle.generate(width=4, height=4, n_agents=2).lasers(1).cooperative().cap(10).take(2))
```

**Builder options** — layout: `random()`, `lanes()`, `clustered()`, `starts(...)` / `exits(...)`.
Obstacles: `lasers(n, placement=..., span=...)`, `walls(n, style=...)`.
Behaviour: `solvable()` (default), `independent()`, `cooperative()`, `sequential(n)`, `interdependent(n)`, or `require(...)`.

See `lle.generator` for the full method reference.

## Custom maps

You can create custom maps from either a plain string or a TOML file.
The plain-string format encodes one tile per token and uses whitespace to
separate tiles.

| Character | Tile | Walkable | Comment |
------------|------|----------|---------|
| `.` | Floor | Yes | The most basic tile. |
| `@` | Wall  | No | A wall that blocks lasers. |
| `X` | Exit  | Yes | An exit tile. The agent can no longer move after reaching it. |
| `G` | Gem   | Yes | A gem to collect. |
| `#` | Box   | Yes | A movable box. Walking into it pushes it one cell further. Blocks lasers of any colour. |
| `S<n>` | Start | Yes | Start position of agent `n`. |
| `L<n><d>` | Laser source | No | Source of a laser of colour `n` (a number) beaming toward the direction `d` (N, S, E, W). |
| `V` | Void | Yes | A void tile. The agent dies if it walks on it |
| `T<d><g>` | Lift | Yes | A lift of group `g` (a number) that moves the agent standing on it one floor up (`d` = `U`) or down (`d` = `D`) when a button of group `g` is pressed. `T<d><g>A<c>` only moves agents of colour `c`. |
| `B<g>` | Button | Yes | A button of group `g`. Taking the `TRIGGER` action on it moves every lift of group `g`. `B<g>A<c>` can only be pressed by agents of colour `c`. |
| `H<g>` | Lever | Yes | A lever of group `g`. Taking the `TRIGGER` action on it switches it on or off; while on, it moves every lift of group `g` at every step. `H<g>A<c>` can only be toggled by agents of colour `c`. |
| `P<g>` | Pressure plate | Yes | A pressure plate of group `g`. It moves every lift of group `g` at every step an agent stands on it. `P<g>A<c>` only reacts to agents of colour `c`. |
| `;` | Floor separator | - | A line starting with `;` starts the floor below: the top floor is written first. |

For instance, the following map string yields the image shown below.

```text
S0 . G . X
S1 @ . . .
L0E . . V V
@  @ . V V
G  . . . X
```
![pdoc logo](../../docs/example_custom.png)

TOML maps are useful when you want richer placement rules, such as random start
positions. Positions can be specified as a list of positions `{i, j}` or as rectangles `{i_min, i_max, j_min, j_max}`,
and the `world_string` field can be used to define the map as discussed above. Lifts and their
actuators can also be placed with the `lifts`, `buttons`, `levers` and `pressure_plates` keys. The full list of authorized
keys is defined by the JSON schema as shown in the below example. Only TOML can switch a lever on
at reset: declare it in `levers` with `on = true` (leave the cell as `.` in `world_string`).

```toml
#:schema https://raw.githubusercontent.com/yamoling/lle/refs/heads/master/resources/lle_toml_schema.json
width = 10 # Optional, deduced from `world_string`
height = 5 # Optional, deduced from `world_string`
exits = [{ j_min = 9 }] # Exits on all cells with j>=9
gems = [{ i = 0, j = 2 }] # One single gem at position (0, 2)
boxes = [{ i = 4, j = 1 }] # One box at position (4, 1)
starts = [{ row = 2}] # All tiles on row=2 are start positions for all agents
levers = [{ group_id = 0, position = { i = 3, j = 0, k = 0 }, on = true }] # A lever that starts on
world_string = '''
X . . . S1 . . . . .
. . . . .  . . . . .
. . . . .  . . . . .
. . . . .  . . . . .
. . . . S2 . . . . .
'''

[[agents]]
# Define a rectangle of possible start positions with both ends included.
# The default minimal value is 0.
# The default maximal value is the width (for j) or height (for i) of the map.
starts = [{ i_min = 0, i_max = 2 }] # Rectangle from (0, 0) to (2, 4) included

[[agents]]
# Deduced from the string map that agent 1 has a start position at (0, 5).

[[agents]]
# Can either start on the 2nd row or on the 7th column.
starts = [{ row = 2 }, { col = 7 }]

[[agents]]
# Start positions can be a mix of rectangles, rows, columns and positions.
starts = [
    { i = 4, j = 9 },
    { i_min = 1, i_max = 3, j_min = 0, j_max = 3 },
    { j_min = 4 },
]
```

## Citing our work
The environment has been presented at [EWRL 2023](https://openreview.net/pdf?id=IPfdjr4rIs) and at [BNAIC 2023](https://bnaic2023.tudelft.nl/static/media/BNAICBENELEARN_2023_paper_124.c9f5d29e757e5ee27c44.pdf) where it received the best paper award.

```
@inproceedings{molinghen2023lle,
  title={Laser Learning Environment: A new environment for coordination-critical multi-agent tasks},
  author={Molinghen, Yannick and Avalos, Raphaël and Van Achter, Mark and Nowé, Ann and Lenaerts, Tom},
  year={2023},
  series={BeNeLux Artificial Intelligence Conference},
  booktitle={BNAIC 2023}
}
```
"""

from .lle import *  # noqa -> prevent import reordering


from .agent import Agent
from .env import LLE
from .generator import generate, GeneratorBuilder
from .observations import ObservationType
from .solver import RequiredCrossings, required_crossings, solve
from .types import AgentId, Colour, LaserId, Position
from .world import Action, EventType, World, WorldEvent, WorldState
from .characterization import is_cooperative, characterize, is_asymmetric, is_sequential, is_convergent, is_divergent
from . import tiles, exceptions, world, agent, env, generator, characterization, solver, observations


from .cooperation import CooperationSampler, CooperationTask

__version__: str
from_file = LLE.from_file
from_str = LLE.from_str
level = LLE.level


__all__ = [
    "CooperationTask",
    "CooperationSampler",
    "AgentId",
    "Colour",
    "LaserId",
    "Position",
    "world",
    "exceptions",
    "tiles",
    "agent",
    "env",
    "generator",
    "solver",
    "characterization",
    "observations",
    "Agent",
    "World",
    "WorldState",
    "Action",
    "EventType",
    "WorldEvent",
    "ObservationType",
    "LLE",
    "__version__",
    "from_file",
    "from_str",
    "level",
    "solve",
    "required_crossings",
    "RequiredCrossings",
    "is_cooperative",
    "is_asymmetric",
    "is_sequential",
    "is_convergent",
    "is_divergent",
    "generate",
    "GeneratorBuilder",
    "characterize",
]
