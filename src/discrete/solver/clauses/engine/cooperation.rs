use std::iter::once;

use itertools::Itertools;

use super::utils::implies;
use crate::solver::{
    Clause, Literal, VarKey,
    clauses::{ClauseEngine, VarPool},
};

impl ClauseEngine {
    /// Generate `Help(helper, beneficiary, t)` variables for time step `t`.
    ///
    /// A help event `helper → beneficiary` at `t` is either:
    /// - **laser help:** the beneficiary stands on one of the helper's laser beam tiles with no box
    ///   upstream on that beam, an occupancy that is only survivable when the helper blocks the beam
    ///   (enforced by the laser clauses, not here). A beam blocked by a box is never help;
    /// - **lift help:** during the step from `t - 1` to `t`, a lift lifted the beneficiary and the
    ///   helper is credited for an actuator that pulsed its group: it pressed the button, stands on
    ///   the pressure plate, or is the last agent who toggled the lever (which is on).
    ///
    /// ```text
    /// help(helper, beneficiary, t) <=> OR_events event
    /// ```
    ///
    /// Beam positions are pooled across **all** of the helper's laser sources, so a single `Help`
    /// variable covers every beam the helper owns. A `Help` variable is materialized **only** when
    /// at least one event is geometrically possible at `t`; otherwise no variable or clause is
    /// emitted.
    pub fn generate_help_clauses(&mut self, t: usize) -> Vec<Clause> {
        self.ctx.update(t);
        let mut clauses = self.lever_owners(t);
        // "Some box stands upstream of this beam tile", per source and beam tile.
        let box_upstream: Vec<Vec<Option<Literal>>> = (0..self.ctx.laser_sources.len())
            .map(|s| self.box_upstream(s, t, &mut clauses))
            .collect();
        for agents in (0..self.ctx.n_agents).permutations(2) {
            let helper = agents[0];
            let beneficiary = agents[1];
            let mut events = vec![];
            for (s, source) in self.ctx.laser_sources.iter().enumerate() {
                if source.owner != Some(helper) {
                    continue;
                }
                let relevant = self.ctx.relevant_laser_tiles(source.laser_id, t);
                for (&pos, &boxed) in source.path.iter().zip(&box_upstream[s]) {
                    if !relevant.contains(&pos) {
                        continue;
                    }
                    // Only reachable occupancies, i.e. the movement layer materialized the variable.
                    let Some(on_beam) = self.pool.get(&VarKey::Agent {
                        agent_id: beneficiary,
                        pos,
                        t,
                    }) else {
                        continue;
                    };
                    events.push(match boxed {
                        None => on_beam,
                        Some(boxed) => and(&mut self.pool, &[on_beam, -boxed], &mut clauses),
                    });
                }
            }
            if t > 0 {
                for (l, lift) in self.ctx.lifts.iter().enumerate() {
                    if !lift.riders.contains(&beneficiary) {
                        continue;
                    }
                    let Some(lifted) = self.pool.get(&VarKey::Lifted {
                        agent_id: beneficiary,
                        lift: l,
                        t: t - 1,
                    }) else {
                        continue;
                    };
                    for (b, button) in self.ctx.buttons.iter().enumerate() {
                        if button.group != lift.group || !button.pressers.contains(&helper) {
                            continue;
                        }
                        let pressed = self.pool.get(&VarKey::Button {
                            button: b,
                            t: t - 1,
                        });
                        let on_button = self.pool.get(&VarKey::Agent {
                            agent_id: helper,
                            pos: button.pos,
                            t: t - 1,
                        });
                        // A pressed button holds a single agent, so the agent on it is the presser.
                        if let (Some(pressed), Some(on_button)) = (pressed, on_button) {
                            events.push(and(
                                &mut self.pool,
                                &[lifted, pressed, on_button],
                                &mut clauses,
                            ));
                        }
                    }
                    for p in 0..self.ctx.plates.len() {
                        let plate = &self.ctx.plates[p];
                        if plate.group != lift.group || !plate.pressers.contains(&helper) {
                            continue;
                        }
                        // Allocated by the lift clauses of step `t` (`ClauseEngine::plate_on`).
                        let on_plate = self
                            .pool
                            .get(&VarKey::OnPlate {
                                plate: p,
                                agent_id: helper,
                                t,
                            })
                            .or_else(|| self.pool.get(&VarKey::agent(helper, plate.pos, t)));
                        if let Some(on_plate) = on_plate {
                            events.push(and(&mut self.pool, &[lifted, on_plate], &mut clauses));
                        }
                    }
                    for (l, lever) in self.ctx.levers.iter().enumerate() {
                        if lever.group != lift.group || !lever.pressers.contains(&helper) {
                            continue;
                        }
                        let on = self.pool.get(&VarKey::LeverOn { lever: l, t });
                        let owner = self.pool.get(&VarKey::LeverOwner {
                            lever: l,
                            agent_id: helper,
                            t,
                        });
                        if let (Some(on), Some(owner)) = (on, owner) {
                            events.push(and(&mut self.pool, &[lifted, on, owner], &mut clauses));
                        }
                    }
                }
            }
            // No possible event: the help event is impossible, so create nothing
            if events.is_empty() {
                continue;
            }
            // Crossing beams can share a tile; keep every literal at most once.
            events.sort_unstable();
            events.dedup();
            let help = self.pool.help(helper, beneficiary, t);
            // event -> help
            for &event in &events {
                clauses.push(implies(event, help));
            }
            // help -> OR(events)
            let mut clause = Vec::with_capacity(1 + events.len());
            clause.push(-help);
            clause.extend(events);
            clauses.push(clause);
        }
        clauses
    }

    /// `owner(l, i, t) <-> (toggle(l, t - 1) & agent(i, pos, t - 1)) | (owner(l, i, t - 1) & !toggle(l, t - 1))`:
    /// the last agent who toggled lever `l` by `t`. Nobody owns a lever before its first toggle.
    fn lever_owners(&mut self, t: usize) -> Vec<Clause> {
        let mut clauses = Vec::new();
        if t == 0 {
            return clauses;
        }
        for l in 0..self.ctx.levers.len() {
            let pos = self.ctx.levers[l].pos;
            let toggle = self.pool.get(&VarKey::Toggle { lever: l, t: t - 1 });
            for agent in self.ctx.levers[l].pressers.clone() {
                let previous = self.pool.get(&VarKey::LeverOwner {
                    lever: l,
                    agent_id: agent,
                    t: t - 1,
                });
                let on_lever = self.pool.get(&VarKey::agent(agent, pos, t - 1));
                let toggled_by = match (toggle, on_lever) {
                    (Some(toggle), Some(on_lever)) => {
                        Some(and(&mut self.pool, &[toggle, on_lever], &mut clauses))
                    }
                    _ => None,
                };
                let kept = match (previous, toggle) {
                    (Some(previous), Some(toggle)) => {
                        Some(and(&mut self.pool, &[previous, -toggle], &mut clauses))
                    }
                    (previous, None) => previous,
                    (None, Some(_)) => None,
                };
                let reasons: Vec<Literal> = toggled_by.into_iter().chain(kept).collect();
                if reasons.is_empty() {
                    continue;
                }
                let owner = self.pool.id(VarKey::LeverOwner {
                    lever: l,
                    agent_id: agent,
                    t,
                });
                clauses.push(once(-owner).chain(reasons.iter().copied()).collect());
                clauses.extend(reasons.into_iter().map(|reason| implies(reason, owner)));
            }
        }
        clauses
    }

    /// For every tile of source `s`'s path, a literal for "a box stands on an earlier tile of the
    /// beam at `t`", or `None` when no box can. A box on a void is destroyed and blocks nothing.
    pub(super) fn box_upstream(
        &mut self,
        s: usize,
        t: usize,
        clauses: &mut Vec<Clause>,
    ) -> Vec<Option<Literal>> {
        let ctx = &self.ctx;
        let mut upstream = None;
        let mut result = Vec::with_capacity(ctx.laser_sources[s].path.len());
        for &pos in &ctx.laser_sources[s].path {
            result.push(upstream);
            let boxes: Vec<Literal> = (0..ctx.n_boxes())
                .filter(|&box_id| {
                    !ctx.is_void(&pos) && ctx.relevant_positions_for_box(box_id, t).contains(&pos)
                })
                .map(|box_id| self.pool.box_at(box_id, pos, t))
                .collect();
            if boxes.is_empty() {
                continue;
            }
            // next <-> upstream | box_1 | ... | box_n
            let next = self.pool.aux();
            clauses.push(
                once(-next)
                    .chain(upstream)
                    .chain(boxes.iter().copied())
                    .collect(),
            );
            for lit in upstream.into_iter().chain(boxes) {
                clauses.push(implies(lit, next));
            }
            upstream = Some(next);
        }
        result
    }

    pub(crate) fn assume_no_cooperation_at(&mut self, t: usize) -> Vec<Literal> {
        self.blockers().assume_no_cooperation_at(t)
    }

    pub fn generate_is_helped(&mut self, horizon: usize) -> Vec<Clause> {
        self.blockers().generate_is_helped(horizon)
    }

    pub fn generate_provides_help(&mut self, horizon: usize) -> Vec<Clause> {
        self.blockers().generate_provides_help(horizon)
    }

    pub fn encode_asymmetry(&mut self, horizon: usize) -> Vec<Clause> {
        self.blockers().encode_asymmetry(horizon)
    }

    pub fn assume_no_asymmetry(&mut self, horizon: usize) -> Vec<Literal> {
        self.blockers().assume_no_asymmetry(horizon)
    }
}

/// A fresh literal defined as the conjunction of `lits`.
pub(super) fn and(pool: &mut VarPool, lits: &[Literal], clauses: &mut Vec<Clause>) -> Literal {
    let and = pool.aux();
    for &lit in lits {
        clauses.push(implies(and, lit));
    }
    clauses.push(once(and).chain(lits.iter().map(|&lit| -lit)).collect());
    and
}

#[cfg(test)]
#[path = "../../../../unit_tests/engine/test_help.rs"]
mod tests;
