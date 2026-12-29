use itertools::Itertools;

use crate::solver::{Clause, clauses::ClauseEngine};

impl ClauseEngine {
    /// In comparison to other clauses, gem collection should be expressed at a single time-step.
    /// The most intuitive formulation of the clause is simply a large OR-clause that checks if
    /// at some point in time, an agent is standing on the gem tile.
    pub fn gems_must_be_collected(&mut self, t: usize) -> Vec<Clause> {
        self.ctx.update(t);
        self.gems
            .iter()
            .map(|gem_pos| {
                // TOML starts can coincide with gems. At t every agent must be on an exit.
                (0..t)
                    .cartesian_product(0..self.ctx.n_agents)
                    .filter(|&(tau, agent)| {
                        self.ctx
                            .relevant_positions_for_agent(agent, tau)
                            .contains(&gem_pos)
                    })
                    .map(|(tau, agent)| self.pool.agent(agent, gem_pos, tau))
                    .collect()
            })
            .collect()
    }
}
