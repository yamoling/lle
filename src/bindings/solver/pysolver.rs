use std::collections::{BTreeMap, BTreeSet};

use pyo3::{exceptions::PyValueError, prelude::*, types::PyAny};
use pyo3_stub_gen::derive::{gen_stub_pyclass, gen_stub_pymethods};

use super::pyclause_generator::extract_solve_mode;
use crate::{
    bindings::{PyAction, PyWorld, pyexceptions::solver_error_to_exception},
    solver::{Crossing, Plan, RequiredCrossings, SolveMode, Solver},
};

fn to_py_plan(plan: Option<Plan>) -> Option<Vec<Vec<PyAction>>> {
    plan.map(|plan| {
        plan.into_iter()
            .map(|joint| joint.iter().map(PyAction::from).collect())
            .collect()
    })
}

type TeamCounts = BTreeMap<usize, usize>;
type AgentCounts = BTreeMap<(usize, usize), usize>;

/// Independent minima over all winning plans through the selected horizon.
/// Keys are source IDs, not colours. The dictionaries include optional events with count zero.
#[gen_stub_pyclass]
#[pyclass(
    name = "RequiredCrossings",
    module = "lle.solver.clauses",
    frozen,
    eq,
    skip_from_py_object
)]
#[derive(PartialEq)]
pub struct PyRequiredCrossings(RequiredCrossings);

#[gen_stub_pymethods]
#[pymethods]
impl PyRequiredCrossings {
    #[new]
    fn new(minimum_crossings: TeamCounts, minimum_crossings_per_agent: AgentCounts) -> Self {
        Self(RequiredCrossings {
            minimum_crossings,
            minimum_crossings_per_agent,
        })
    }

    /// The two count maps fully determine the immutable result, including optional sources.
    fn __getnewargs__(&self) -> (TeamCounts, AgentCounts) {
        (self.minimum_crossings(), self.minimum_crossings_per_agent())
    }

    /// Minimum total number of crossings per laser ID.
    #[getter]
    fn minimum_crossings(&self) -> TeamCounts {
        self.0.minimum_crossings.clone()
    }

    /// Minimum number of crossings per (agent ID, laser ID) pair.
    #[getter]
    fn minimum_crossings_per_agent(&self) -> AgentCounts {
        self.0.minimum_crossings_per_agent.clone()
    }

    /// Sources that someone must cross, even when the agents are interchangeable.
    #[getter]
    fn required_lasers(&self) -> BTreeSet<usize> {
        self.0
            .minimum_crossings
            .iter()
            .filter_map(|(&id, &n)| (n > 0).then_some(id))
            .collect()
    }

    /// Individual obligations as (agent ID, laser ID) pairs.
    #[getter]
    fn required_agent_laser_pairs(&self) -> BTreeSet<(usize, usize)> {
        self.0
            .minimum_crossings_per_agent
            .iter()
            .filter_map(|(&pair, &n)| (n > 0).then_some(pair))
            .collect()
    }

    fn __repr__(&self) -> String {
        format!(
            "RequiredCrossings(minimum_crossings={:?}, minimum_crossings_per_agent={:?})",
            self.0.minimum_crossings, self.0.minimum_crossings_per_agent
        )
    }
}

/// The Rust core of `lle.solver.Solver`: generates the clauses and solves them with CaDiCaL
/// without handing them to Python.
///
/// Arguments are not validated here; use `lle.solver.Solver` instead.
#[gen_stub_pyclass]
#[pyclass(name = "Solver", module = "lle.solver.clauses")]
pub struct PySolver {
    inner: Solver,
}

#[gen_stub_pymethods]
#[pymethods]
impl PySolver {
    /// Build a solver for `world`, considering plans of length up to `t_max`.
    ///
    /// # Raises
    /// - `ValueError`: if two agents share a colour.
    #[new]
    fn new(world: &PyWorld, t_max: usize) -> PyResult<Self> {
        let inner = world
            .with_world(|world| Solver::new(world, t_max))
            .map_err(solver_error_to_exception)?;
        Ok(Self { inner })
    }

    /// A cheap admissible lower bound on the length of any valid plan.
    #[getter]
    fn solution_lower_bound(&self) -> usize {
        self.inner.solution_lower_bound()
    }

    /// Return the independent minima for all wins through the solver horizon, or None.
    #[pyo3(signature = (*, crossing="traversal", collect_gems=false))]
    fn required_crossings(
        &mut self,
        py: Python,
        #[gen_stub(override_type(
            type_repr = "typing.Literal['entry', 'traversal', 'cooperative']",
            imports = ("typing",)
        ))]
        crossing: &str,
        collect_gems: bool,
    ) -> PyResult<Option<PyRequiredCrossings>> {
        let kind = match crossing {
            "entry" => Crossing::Entry,
            "traversal" => Crossing::Traversal,
            "cooperative" => Crossing::Cooperative,
            _ => {
                return Err(PyValueError::new_err(format!(
                    "Invalid crossing {crossing:?}. Expected 'entry', 'traversal' or 'cooperative'."
                )));
            }
        };
        let inner = &mut self.inner;
        py.detach(|| inner.required_crossings(kind, collect_gems))
            .map(|result| result.map(PyRequiredCrossings))
            .map_err(solver_error_to_exception)
    }

    /// Find a plan of exactly `path_length` joint actions, or `None` if there is none.
    ///
    /// # Raises
    /// - `ValueError`: if `mode` is invalid.
    #[pyo3(signature = (path_length, mode=None, collect_gems=false, shuffle=false))]
    fn solve(
        &mut self,
        py: Python,
        path_length: usize,
        #[gen_stub(override_type(
            type_repr = "typing.Literal['standard', 'no-cooperation', 'no-asymmetric', 'no-mutual', 'no-fully-coupled', 'no-sequence', 'no-interdependence', 'no-convergence', 'no-divergence'] | builtins.str | SolveMode | None",
            imports = ("typing",)
        ))]
        mode: Option<Py<PyAny>>,
        collect_gems: bool,
        shuffle: bool,
    ) -> PyResult<Option<Vec<Vec<PyAction>>>> {
        let mode = match mode {
            Some(mode) => extract_solve_mode(py, mode)?,
            None => SolveMode::Standard,
        };
        let inner = &mut self.inner;
        let plan = py
            .detach(|| inner.solve(path_length, mode, collect_gems, shuffle))
            .map_err(solver_error_to_exception)?;
        Ok(to_py_plan(plan))
    }

    /// Find the shortest plan from `t_min` (at least `solution_lower_bound`) through `t_max`, or
    /// `None` if there is none.
    ///
    /// # Raises
    /// - `ValueError`: if `mode` is invalid.
    #[pyo3(signature = (mode=None, t_min=None, collect_gems=false, shuffle=false))]
    fn find_shortest(
        &mut self,
        py: Python,
        #[gen_stub(override_type(
            type_repr = "typing.Literal['standard', 'no-cooperation', 'no-asymmetric', 'no-mutual', 'no-fully-coupled', 'no-sequence', 'no-interdependence', 'no-convergence', 'no-divergence'] | builtins.str | SolveMode | None",
            imports = ("typing",)
        ))]
        mode: Option<Py<PyAny>>,
        t_min: Option<usize>,
        collect_gems: bool,
        shuffle: bool,
    ) -> PyResult<Option<Vec<Vec<PyAction>>>> {
        let mode = match mode {
            Some(mode) => extract_solve_mode(py, mode)?,
            None => SolveMode::Standard,
        };
        let inner = &mut self.inner;
        let plan = py
            .detach(|| inner.find_shortest(mode, t_min, collect_gems, shuffle))
            .map_err(solver_error_to_exception)?;
        Ok(to_py_plan(plan))
    }
}
