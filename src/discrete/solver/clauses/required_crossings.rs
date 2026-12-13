//! Independent cardinality minima over the same bounded set of winning trajectories.
use std::collections::BTreeMap;

use super::{ClauseEngine, ClauseGenerator, Literal, VarPool};
use crate::Position;
use crate::shared::{AgentId, LaserId};
use crate::solver::{SatSolver, errors::SolverError};

/// Events are measured on the source's geometric beam, using post-step positions.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Crossing {
    /// An agent moves from outside the beam onto it. This includes the owner.
    Entry,
    /// An agent enters from one side and leaves on the opposite side.
    Traversal,
    /// A traversal requiring another agent to block this source during the visit.
    Cooperative,
}

/// Each value is the minimum over all winning plans, including zero for optional events.
/// Different minima can have different witnesses.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct RequiredCrossings {
    /// Minimum total across the team for each laser source.
    pub minimum_crossings: BTreeMap<LaserId, usize>,
    /// Minimum for each (agent, laser source) pair.
    pub minimum_crossings_per_agent: BTreeMap<(AgentId, LaserId), usize>,
}

impl ClauseGenerator {
    pub(in crate::discrete::solver) fn required_crossings(
        &mut self,
        horizon: usize,
        crossing: Crossing,
        collect_gems: bool,
    ) -> Result<Option<RequiredCrossings>, SolverError> {
        let mut sat = SatSolver::new();
        sat.add_clauses(&self.bounded_wins(horizon, collect_gems))?;
        let engine = &mut self.engine;
        let mut sources = Vec::new();
        for index in 0..engine.ctx.laser_sources.len() {
            let id = engine.ctx.laser_sources[index].laser_id;
            let mut clauses = vec![];
            let agents: Vec<_> = (0..engine.ctx.n_agents)
                .map(|agent| engine.crossing_events(index, agent, horizon, crossing, &mut clauses))
                .collect();
            sat.add_clauses(&clauses)?;
            sources.push((id, agents));
        }
        // Establish feasibility even when there are no lasers. This first witness also
        // eliminates every event it avoids, without an extra SAT call.
        if !sat.solve(&[])? {
            return Ok(None);
        }
        let witness = sat.model().expect("satisfiable formula");
        let mut result = RequiredCrossings::default();
        for (index, (id, agents)) in sources.into_iter().enumerate() {
            let mut team = vec![];
            let mut lower = 0;
            for (agent, events) in agents.into_iter().enumerate() {
                let forced = engine.separates_exits(index, agent, crossing);
                // In unit tests, independently check each geometric proof against SAT.
                #[cfg(test)]
                if forced {
                    let avoid: Vec<_> = events.iter().map(|lit| -lit).collect();
                    assert!(!sat.solve(&avoid)?, "agent {agent} can avoid source {id}");
                }
                let minimum = minimise(
                    &mut sat,
                    &mut engine.pool,
                    &events,
                    &witness,
                    usize::from(forced),
                )?;
                result
                    .minimum_crossings_per_agent
                    .insert((agent, id), minimum);
                lower += minimum;
                team.extend(events);
            }
            // Every win meets all individual lower bounds. Interchangeable agents may
            // nevertheless have to perform more crossings collectively.
            let minimum = minimise(&mut sat, &mut engine.pool, &team, &witness, lower)?;
            result.minimum_crossings.insert(id, minimum);
        }
        Ok(Some(result))
    }
}

impl ClauseEngine {
    /// A beam covering every walkable cell of a row or column separates opposite sides.
    /// If all exits are across it, a walk must complete at least one traversal. This saves
    /// the SAT solver from proving a geometric cut through many equivalent timed paths.
    /// Any gap, usable lift or possible substitute blocker leaves the proof to SAT.
    fn separates_exits(&self, index: usize, agent: AgentId, crossing: Crossing) -> bool {
        let source = &self.ctx.laser_sources[index];
        let Some(&first) = source.path.first() else {
            return false;
        };
        if !self.ctx.lifts.is_empty()
            || (crossing == Crossing::Cooperative
                && (self.ctx.n_boxes() != 0
                    || source.owner.is_none()
                    || source.owner == Some(agent)))
        {
            return false;
        }
        let axis = |p: Position| if source.horizontal { p.i } else { p.j };
        let start = self.ctx.start_pos[agent];
        let side = axis(start).cmp(&axis(first));
        if start.k != first.k
            || side.is_eq()
            || !self
                .exits
                .iter()
                .filter(|p| p.k == first.k)
                .all(|p| axis(p).cmp(&axis(first)) == side.reverse())
        {
            return false;
        }
        let floor = &self.ctx.neighbours[first.k];
        let walkable = if source.horizontal {
            floor[first.i]
                .iter()
                .filter(|cell| !cell.is_empty())
                .count()
        } else {
            floor.iter().filter(|row| !row[first.j].is_empty()).count()
        };
        walkable == source.path.iter().filter(|p| !self.ctx.is_void(p)).count()
    }
}

/// Search under temporary upper bounds. The sequential counter only needs forward
/// implications: a true prefix count forces its threshold literal, and if the count is
/// smaller, assigning all threshold literals their exact values satisfies the counter.
/// None of these definitions restricts a later query after its assumption is released.
fn minimise(
    sat: &mut SatSolver,
    pool: &mut VarPool,
    events: &[Literal],
    witness: &[Literal],
    mut lower: usize,
) -> Result<usize, SolverError> {
    let mut upper = events
        .iter()
        .filter(|&&lit| witness[lit.unsigned_abs() as usize - 1] == lit)
        .count();
    // A concrete winning witness always takes precedence over a shortcut.
    // If a bound ever contradicts one, fall back to the full search.
    if lower > upper {
        lower = 0;
    }
    if lower == upper {
        return Ok(lower);
    }
    if upper == 1 {
        let avoid: Vec<_> = events.iter().map(|lit| -lit).collect();
        return Ok(usize::from(!sat.solve(&avoid)?));
    }
    // counts[k] is forced once the prefix has at least k + 1 events.
    let mut counts: Vec<Literal> = vec![];
    for &event in events {
        let mut next = Vec::with_capacity(upper.min(counts.len() + 1));
        for k in 0..upper.min(counts.len() + 1) {
            let threshold = pool.aux();
            if k == 0 {
                sat.add_clause(&[-event, threshold])?;
            } else {
                sat.add_clause(&[-event, -counts[k - 1], threshold])?;
            }
            if k < counts.len() {
                sat.add_clause(&[-counts[k], threshold])?;
            }
            next.push(threshold);
        }
        counts = next;
    }
    while lower < upper {
        let bound = lower + (upper - lower) / 2;
        if sat.solve(&[-counts[bound]])? {
            upper = bound;
        } else {
            lower = bound + 1;
        }
    }
    Ok(lower)
}
