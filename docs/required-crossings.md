# Which lasers must the team cross?

Use `lle.required_crossings` to find the minimum crossing counts that every win must satisfy. The analysis covers the discrete world from its sampled starts, for every completion time up to and including `t_max`. A win requires every agent to exit alive. With `collect_gems=True`, it also requires every gem.

```python
import lle
from lle.solver import Solver

world = lle.World.level(6)
solver = Solver(world, t_max=30)
exits = solver.required_crossings()
gems = solver.required_crossings(collect_gems=True)
assert exits is not None and gems is not None

print(exits.minimum_crossings)  # {0: 0, 1: 4, 2: 4}
print(gems.minimum_crossings)   # {0: 2, 1: 4, 2: 4}
print(gems.required_lasers)     # {0, 1, 2}
print(gems.minimum_crossings_per_agent[2, 0])  # 2

# The standalone call constructs a fresh solver.
assisted = lle.required_crossings(world, 30, crossing="cooperative", collect_gems=True)
assert assisted is not None
print(assisted.minimum_crossings)  # {0: 0, 1: 3, 2: 3}
```

A result of `None` means the objective is infeasible within the horizon. An empty set of required lasers means a win exists and each source can individually be avoided. It may still be necessary to cross *one of* several alternative sources. Increasing the horizon may make detours feasible.

## Reading the result

- `minimum_crossings` maps each source's `laser_id` to the minimum total across agents. Use `world.laser_sources` to look up positions and colours. Two sources of the same colour have distinct IDs.
- `minimum_crossings_per_agent` maps each `(agent_id, laser_id)` to its minimum. Both dictionaries include zero counts.
- `required_lasers` and `required_agent_laser_pairs` contain the keys with positive minima in the respective dictionaries.

The result can be pickled for reuse in worker processes. Store the map configuration, horizon, event definition and gem flag alongside it when caching results across runs.

Each minimum has its own proof. A single plan need not attain all minima at once. If either of two agents can cross a source on behalf of the team, both individual minima can be zero while the team minimum is one.

## Choosing the event

The default `"traversal"` tracks passage through a bottleneck. Stepping onto a beam and retreating to the same side leaves the agent on the original side of the bottleneck, so it earns no progress. On level 6 with all gems, source 2 requires five entries but only four complete traversals. The solver computes quotas and the reward tracker records progress using the same event.

The solver and shaping strategy compare positions before and after each joint action. An intermediate position on a lift during a step is invisible to both. The beam includes its full geometric span, including tiles protected by a blocker. Disabled sources have zero counts. The discrete solver and cooperation checks also treat sources disabled at solver construction as inactive. Create a fresh solver after enabling or disabling a source.

| `crossing` | Event |
| --- | --- |
| `"entry"` | An agent moves from outside the beam onto it. This includes the owner. |
| `"traversal"` (default) | An agent enters from one perpendicular side and leaves on the opposite side on the same floor. |
| `"cooperative"` | A non-owner completes a traversal and needed the owner's help on at least one step of that visit. An upstream box makes that step unassisted. |

Waiting and moving along a beam preserve a visit. Returning to the entry side ends the visit without completing a traversal. Starting on a beam gives no credit. Ending on it can earn an entry. At an intersection, each source is tracked independently.

## Using the counts for shaping

```python
import lle

env = lle.level(6).pbrs(
    lasers_to_reward="required",
    t_max=30,
    collect_gems=True,
    crossing="traversal",
    gamma=0.99,
    reward_value=0.1,
    with_extras="joint",
).build()
obs, state = env.reset()
```

The builder analyses the world once. Each event first fills the acting agent's individual quota for the source. Surplus events fill the shared remainder, equal to the team minimum minus the sum of individual minima. A single event earns credit once per source. After all quotas for a source are met, further crossings give no progress. The counts alone cannot distinguish every useful crossing from a detour.

The potential is the negative number of remaining crossings times `reward_value`. The shaping reward is $\gamma\Phi(s')-\Phi(s)$, with zero terminal potential on success and death. Use the learner's discount factor. With a discount below one, waiting can give a small positive shaping term. Early death can produce a large positive terminal correction when many crossings remain. Over a complete discounted episode these terms telescope to a constant for a fixed start. Choose a scale appropriate to the base reward, or call `.multi_objective()` before `.pbrs(...)` to inspect shaping separately.

The potential depends on crossing history. Two visits to the same `WorldState` can have different outstanding quotas. For a Markov description, include the quota counters and, for traversals in progress, the entry side and whether another agent helped. The extras expose progress but omit these in-progress details. Turning extras off hides the progress too. This affects what the policy can observe. The discounted sum still telescopes along each completed trajectory regardless of what the policy observes.

The default extras show individual progress fractions in source order for required sources, followed by shared progress for sources with a remainder. An absent individual quota displays zero. `"joint"` flattens all individual rows and appends the shared fractions once. `False` disables the extras. Reset and state restoration start new histories since world states do not contain crossing counts. This also applies to ordinary PBRS when calling `env.set_state(...)`. The reward and extras now both start from the restored positions. Restoring onto a beam does not earn an entry bonus.

### Scope

- The horizon and gem flag select the analysis objective. They do not change environment termination or impose a time limit. If a training wrapper truncates episodes, handle bootstrapping or the terminal potential consistently.
- Required shaping expects a fixed configuration. Random starts and random laser colours are rejected. Rebuild the environment after editing the world. For standalone queries, construct a new solver after resampling or changing any source. Repeated queries on one solver reuse results.
- The analysis inherits the discrete SAT solver's modelling constraints, including unique agent colours and the exclusion of plans that rely on a lift being cancelled by an occupied destination. A proof applies to the plans represented by this solver.
- Exact-length solving is unchanged. For crossing queries the solver allows agents to idle at exits after winning, covering shorter plans in one formula. It checks feasibility, uses a winning plan to bound each count, and minimizes the counts under temporary SAT assumptions.

See the [six-level benchmark](required-crossings-benchmark.md) for timings and team counts. To measure fresh calls in a release build, run `timeout 60 python examples/required_crossings.py --crossing traversal --t-max 30 --repeats 3`. The script excludes imports and world construction and includes solver construction.
