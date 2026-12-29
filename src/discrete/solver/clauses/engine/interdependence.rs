use crate::solver::{Clause, clauses::ClauseEngine};

impl ClauseEngine {
    pub fn generate_interdependence_clauses(&mut self, t: usize, order: usize) -> Vec<Clause> {
        self.ctx.update(t);
        let patterns = self.interdependence_patterns(order);
        self.blockers()
            .generate_interdependence_clauses(t, order, &patterns)
    }
}

#[cfg(test)]
#[path = "../../../../unit_tests/engine/test_cycles.rs"]
mod tests;
