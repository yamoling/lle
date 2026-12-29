use super::{cooperation::and, utils::implies};
use crate::{
    solver::{
        Clause, Crossing, Literal, VarKey,
        clauses::{ClauseEngine, VarPool},
    },
    tiles::CardinalDirection::{East, North, South, West},
};

impl ClauseEngine {
    /// Return one literal per possible event during steps 1 through `horizon`. The movement
    /// and laser clauses must already exist. Only post-step positions count, as in the
    /// environment. Each event is an equivalence so minima and model counts agree.
    pub(crate) fn crossing_events(
        &mut self,
        source_index: usize,
        agent: usize,
        horizon: usize,
        crossing: Crossing,
        clauses: &mut Vec<Clause>,
    ) -> Vec<Literal> {
        let source = &self.ctx.laser_sources[source_index];
        let cooperative = crossing == Crossing::Cooperative;
        if source.path.is_empty()
            || (cooperative && (source.owner.is_none() || source.owner == Some(agent)))
        {
            return vec![];
        }
        let directions = if source.horizontal {
            [North, South]
        } else {
            [West, East]
        };
        let mut events = Vec::new();
        let mut previous_beam: Option<Literal> = None;
        let mut previous_sides = [None; 2];
        // While on the beam, remember which side we entered from and whether the
        // owner has helped at least once. None is the constant false throughout.
        let mut entered_from = [None; 2];
        let mut helped = None;
        let track_boxes = cooperative && self.ctx.n_boxes() > 0;
        for t in 0..=horizon {
            let path = &self.ctx.laser_sources[source_index].path;
            let occupied = path
                .iter()
                .filter_map(|&pos| self.pool.get(&VarKey::agent(agent, pos, t)))
                .collect();
            let beam = any(&mut self.pool, occupied, clauses);
            if crossing == Crossing::Entry {
                if t > 0
                    && let Some(on) = beam
                {
                    events.push(match previous_beam {
                        None => on,
                        Some(prev) => and(&mut self.pool, &[on, -prev], clauses),
                    });
                }
                previous_beam = beam;
                continue;
            }

            // Only neighbours perpendicular to the beam, on its own floor, are
            // valid entry and departure cells. A floor change breaks the visit.
            let sides = directions.map(|direction| {
                let cells = path
                    .iter()
                    .filter_map(|&pos| (pos + direction).ok())
                    .filter_map(|pos| self.pool.get(&VarKey::agent(agent, pos, t)))
                    .collect();
                any(&mut self.pool, cells, clauses)
            });
            let mut completed = vec![];
            for side in 0..2 {
                if let (Some(from), Some(to)) = (entered_from[side], sides[1 - side]) {
                    completed.push(and(&mut self.pool, &[from, to], clauses));
                }
                entered_from[side] = beam.and_then(|on| {
                    let origins = [previous_sides[side], entered_from[side]]
                        .into_iter()
                        .flatten()
                        .collect();
                    let origin = any(&mut self.pool, origins, clauses)?;
                    Some(and(&mut self.pool, &[on, origin], clauses))
                });
            }
            previous_sides = sides;
            if let Some(done) = any(&mut self.pool, completed, clauses) {
                if !track_boxes {
                    // Without boxes, a non-owner can survive only with the owner's help.
                    events.push(done);
                } else if let Some(help) = helped {
                    events.push(and(&mut self.pool, &[done, help], clauses));
                }
            }

            if track_boxes {
                helped = self.visit_help(source_index, agent, t, helped, beam, clauses);
            }
        }
        events
    }

    /// The current visit has involved help if the previous step had help and
    /// the agent stayed on the beam, or if no box shields it at this step.
    fn visit_help(
        &mut self,
        source_index: usize,
        agent: usize,
        t: usize,
        previous: Option<Literal>,
        beam: Option<Literal>,
        clauses: &mut Vec<Clause>,
    ) -> Option<Literal> {
        let beam = beam?;
        let upstream = self.box_upstream(source_index, t, clauses);
        let mut reasons = Vec::new();
        if let Some(prev) = previous {
            reasons.push(and(&mut self.pool, &[prev, beam], clauses));
        }
        let path = &self.ctx.laser_sources[source_index].path;
        for (&pos, boxed) in path.iter().zip(upstream) {
            if let Some(on) = self.pool.get(&VarKey::agent(agent, pos, t)) {
                reasons.push(match boxed {
                    None => on,
                    Some(boxed) => and(&mut self.pool, &[on, -boxed], clauses),
                });
            }
        }
        any(&mut self.pool, reasons, clauses)
    }
}

/// A literal equivalent to the disjunction, folding empty and singleton cases.
fn any(pool: &mut VarPool, mut lits: Vec<Literal>, clauses: &mut Vec<Clause>) -> Option<Literal> {
    if lits.len() <= 1 {
        return lits.pop();
    }
    let result = pool.aux();
    clauses.extend(lits.iter().map(|&lit| implies(lit, result)));
    lits.push(-result);
    clauses.push(lits);
    Some(result)
}

#[cfg(test)]
#[path = "../../../../unit_tests/engine/test_crossings.rs"]
mod tests;
