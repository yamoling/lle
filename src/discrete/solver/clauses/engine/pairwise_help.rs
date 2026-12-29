use crate::solver::{Clause, clauses::ClauseEngine};
pub use marlcoop::blocking::FixedEndpoint;
use marlcoop::blocking::Pool;
impl ClauseEngine {
    pub fn generate_pairwise_help_clauses(&mut self, horizon: usize) -> Vec<Clause> {
        self.blockers().generate_pairwise_help_clauses(horizon)
    }

    pub fn generate_no_fully_coupled_clauses(&self, horizon: usize) -> Vec<Clause> {
        self.pool
            .generate_no_fully_coupled_clauses(self.ctx.n_agents, horizon)
    }

    pub(super) fn generate_degree_blocking_clauses(
        &self,
        horizon: usize,
        k: usize,
        fixed: FixedEndpoint,
    ) -> Vec<Clause> {
        self.pool
            .generate_degree_blocking_clauses(self.ctx.n_agents, horizon, k, fixed)
    }
}

#[cfg(test)]
#[path = "../../../../unit_tests/engine/test_pairwise_help.rs"]
mod tests;
