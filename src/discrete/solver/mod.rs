mod clauses;
mod context;
pub mod errors;
use marlcoop::{interdependence, sequences};
mod planner;
pub mod position_set;
mod sat_solver;

mod solve_mode;

pub use clauses::{
    Clause, ClauseGenerator, Crossing, DeltaStream, Literal, RequiredCrossings, VarKey,
};
pub use planner::{Plan, Solver};
pub use sat_solver::SatSolver;
pub use solve_mode::{SolveMode, SolveModeParameter};

#[cfg(test)]
#[path = "../../unit_tests/test_required_crossings.rs"]
mod test_required_crossings;
