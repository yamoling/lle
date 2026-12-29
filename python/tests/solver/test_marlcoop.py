import lle
import marlcoop as coop


def test_admission_requirement_and_replay():
    task = lle.CooperationTask(lle.World.level(6))
    cert = coop.certify(task, coop.inter(2), horizon=25)
    assert cert.requires
    assert task.analyse(cert.witness).satisfies(coop.seq(2))
    assert cert.counterexample is None


def test_independent():
    task = lle.CooperationTask(lle.World("S0 . X"))
    assert not coop.Solver(task, 1).certify(coop.coop()).solvable
    cert = coop.Solver(task, 3).certify(coop.coop())
    assert cert.solvable and not cert.admits
    assert len(cert.counterexample) == 2
    assert task.analyse(cert.counterexample).n_vertices == 1


def test_legacy_graph_counts_participants():
    from lle.characterization.plan import TemporalCooperationGraph

    assert TemporalCooperationGraph.empty().n_vertices == 0
    graph = TemporalCooperationGraph([coop.Help(0, 2, 1)])
    assert set(graph.vertices) == {0, 2}
    assert graph.n_vertices == 2


def test_pool():
    tasks = coop.generate(
        lle.CooperationSampler(width=3, height=3, n_agents=2, n_walls=0), ~coop.Admits(coop.coop()), horizon=6, size=2, seed=42
    )
    assert len(tasks) == 2
    for task in tasks:
        assert coop.Solver(task, 6).solve() is not None
