use crate::solver::{Clause, clauses::ClauseEngine};

impl ClauseEngine {
    pub fn generate_sequence_clauses(&mut self, t: usize, length: usize) -> Vec<Clause> {
        self.ctx.update(t);
        let n_helpers = self.potential_helpers().len();
        let max_temporal_edges = n_helpers
            .saturating_mul(self.ctx.n_agents.saturating_sub(1))
            .saturating_mul(self.ctx.t_max + 1);
        if length == 0 || length > max_temporal_edges {
            return Vec::new();
        }

        let patterns = self.sequence_patterns(length);
        self.blockers()
            .generate_sequence_clauses(t, length, &patterns)
    }
}

#[cfg(test)]
#[path = "../../../../unit_tests/engine/test_sequences.rs"]
mod tests;
