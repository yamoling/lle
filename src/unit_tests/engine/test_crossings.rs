use crate::{
    World,
    solver::{Crossing, SatSolver, VarKey, clauses::ClauseEngine},
};

/// Pin a winning path and check both directions of every event definition: a second
/// model must never be able to change any of the event bits for this path.
fn assert_counts(map: &str, paths: &[&[(usize, usize)]], agent: usize, expected: [usize; 3]) {
    let world = World::try_from(map).unwrap();
    let horizon = paths[0].len();
    let mut engine = ClauseEngine::new(&world, horizon);
    let mut clauses = vec![];
    for t in 0..=horizon {
        clauses.extend(engine.generate_movement_clauses(t));
        clauses.extend(engine.generate_laser_clauses(t));
    }
    clauses.extend(engine.objective(horizon, false));
    for (a, path) in paths.iter().enumerate() {
        for (t, &pos) in path.iter().enumerate() {
            clauses.push(vec![
                engine
                    .pool
                    .get(&VarKey::agent(a, pos.into(), t + 1))
                    .unwrap(),
            ]);
        }
    }
    let events = [Crossing::Entry, Crossing::Traversal, Crossing::Cooperative]
        .map(|mode| engine.crossing_events(0, agent, horizon, mode, &mut clauses));
    let mut solver = SatSolver::new();
    solver.add_clauses(&clauses).unwrap();
    assert!(solver.solve(&[]).unwrap());
    let model = solver.model().unwrap();
    let is_true = |lit: i32| model[lit.unsigned_abs() as usize - 1] == lit;
    for (bits, count) in events.iter().zip(expected) {
        assert_eq!(bits.iter().filter(|&&lit| is_true(lit)).count(), count);
    }
    let different: Vec<_> = events
        .iter()
        .flatten()
        .map(|&lit| if is_true(lit) { -lit } else { lit })
        .collect();
    solver.add_clause(&different).unwrap();
    assert!(!solver.solve(&[]).unwrap());
}

#[test]
fn reverse_then_walk_along_beam_then_cross() {
    assert_counts(
        "@ S0 .\nL0E . .\n@ . X",
        &[&[(1, 1), (0, 1), (1, 1), (1, 1), (1, 2), (2, 2)]],
        0,
        [2, 1, 0],
    );
}

#[test]
fn vertical_beam_both_directions() {
    assert_counts(
        "@ L0S @\nS0 . .\nX . .",
        &[&[(1, 1), (1, 2), (2, 2), (2, 1), (2, 0)]],
        0,
        [2, 2, 0],
    );
}

#[test]
fn initial_occupancy_is_neither_entry_nor_traversal() {
    assert_counts("L0E S0\n@ X", &[&[(1, 1)]], 0, [0, 0, 0]);
}

#[test]
fn box_blocked_beam_is_not_cooperative() {
    let map = "@ S0 @ X\nL0E . # .\n@ X @ S1";
    let paths: &[&[(usize, usize)]] = &[&[(1, 1), (2, 1)], &[(1, 3), (0, 3)]];
    assert_counts(map, paths, 1, [1, 1, 0]);
    assert_counts(&map.replace('#', "."), paths, 1, [1, 1, 1]);
}

#[test]
fn owner_help_persists_only_for_the_current_visit() {
    // At t=1 the owner blocks the beam. At t=2 agent 2 pushes a box into
    // the beam. Agent 1 finishes the first traversal and returns unaided.
    assert_counts(
        "@ S0 @ @ .\nL0E . . . .\n@ X # X S1\n@ @ S2 @ @\n@ @ X @ @",
        &[
            &[(1, 1), (2, 1), (2, 1), (2, 1), (2, 1), (2, 1)],
            &[(1, 4), (1, 4), (0, 4), (1, 4), (2, 4), (2, 3)],
            &[(3, 2), (2, 2), (3, 2), (4, 2), (4, 2), (4, 2)],
        ],
        1,
        [2, 2, 1],
    );
}

#[test]
fn shared_tile_crosses_only_the_perpendicular_beam() {
    // The only path follows the horizontal beam straight across the vertical beam.
    let world = World::try_from("@ @ L0S @\nL0E S0 . X").unwrap();
    let mut solver = crate::solver::Solver::new(&world, 2).unwrap();
    for mode in [Crossing::Entry, Crossing::Traversal] {
        let result = solver.required_crossings(mode, false).unwrap().unwrap();
        for (pos, source) in world.sources() {
            assert_eq!(
                result.minimum_crossings[&source.laser_id()],
                usize::from(pos.i == 0)
            );
        }
    }
}
