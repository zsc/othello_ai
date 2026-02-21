from othello.coords import coord_to_index
from othello.game import apply_action, initial_state
from othello.record import GameRecord, MoveEval


def test_record_save_load_roundtrip(tmp_path):
    s0 = initial_state()
    rec = GameRecord.new(s0, meta={"note": "hello"})

    s1 = apply_action(s0, coord_to_index("c4"))
    rec.append(coord_to_index("c4"), s1, eval=MoveEval(q=0.61, visits=123, sims=200))
    s2 = apply_action(s1, coord_to_index("c3"))
    rec.append(coord_to_index("c3"), s2)

    path = tmp_path / "game.json"
    rec.save(path)

    loaded = GameRecord.load(path, validate=True)
    assert loaded.actions == rec.actions
    assert loaded.states == rec.states
    assert loaded.evals == rec.evals
    assert loaded.meta["note"] == "hello"


def test_record_undo():
    s0 = initial_state()
    rec = GameRecord.new(s0)
    s1 = apply_action(s0, coord_to_index("c4"))
    rec.append(coord_to_index("c4"), s1)
    rec.undo()
    assert rec.actions == []
    assert rec.evals == []
    assert rec.current_state() == s0
