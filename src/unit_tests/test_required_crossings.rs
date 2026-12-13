use crate::{
    World,
    solver::{Crossing, SolveMode, Solver},
};

#[test]
fn return_trip_and_reuse() {
    // All exits are on the starting side of the beam. The gem requires a return trip.
    let world = World::try_from("S0 . X\nL0E . @\n@ G @").unwrap();
    let mut solver = Solver::new(&world, 8).unwrap();
    for (gems, expected) in [(true, 2), (false, 0), (true, 2)] {
        for crossing in [Crossing::Entry, Crossing::Traversal, Crossing::Cooperative] {
            let result = solver.required_crossings(crossing, gems).unwrap().unwrap();
            let minimum = if crossing == Crossing::Cooperative {
                0
            } else {
                expected
            };
            assert_eq!(result.minimum_crossings[&0], minimum);
            assert_eq!(result.minimum_crossings_per_agent[&(0, 0)], minimum);
        }
        let plan = solver
            .solve(8, SolveMode::Standard, gems, false)
            .unwrap()
            .unwrap();
        assert_eq!(plan.len(), 8);
    }
}

#[test]
fn unsolvable_is_distinct_from_no_requirements() {
    let world = World::try_from("S0 X G").unwrap();
    let mut solver = Solver::new(&world, 3).unwrap();
    assert!(
        solver
            .required_crossings(Crossing::Entry, true)
            .unwrap()
            .is_none()
    );
    let result = solver
        .required_crossings(Crossing::Entry, false)
        .unwrap()
        .unwrap();
    assert!(result.minimum_crossings.is_empty());
    assert!(result.minimum_crossings_per_agent.is_empty());
}
