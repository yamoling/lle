use super::{Clause, Literal, errors::SolverError};

/// Compatibility façade for the shared incremental SAT backend.
#[derive(Default)]
pub struct SatSolver(marlcoop::SatSolver);

impl SatSolver {
    pub fn new() -> Self {
        Self::default()
    }
    pub fn add_clause(&mut self, clause: &[Literal]) -> Result<(), SolverError> {
        Ok(self.0.add_clause(clause)?)
    }
    pub fn add_clauses<'a>(
        &mut self,
        clauses: impl IntoIterator<Item = &'a Clause>,
    ) -> Result<(), SolverError> {
        Ok(self.0.add_clauses(clauses)?)
    }
    pub fn solve(&mut self, assumptions: &[Literal]) -> Result<bool, SolverError> {
        Ok(self.0.solve(assumptions)?)
    }
    pub fn model(&self) -> Option<Vec<Literal>> {
        self.0.model()
    }
}

#[cfg(test)]
#[path = "../../unit_tests/test_sat_solver.rs"]
mod tests;
