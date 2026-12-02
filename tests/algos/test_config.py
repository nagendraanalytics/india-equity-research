

def test_composite_weights_loaded_and_validated(tmp_path):
    import pytest
    from ier.algos.config import load_algo_config
    p = tmp_path / "a.yaml"
    p.write_text("composite_weights: {mom_6m: 2, rsi14: 0}\n")
    assert load_algo_config(p)["composite_weights"] == {"mom_6m": 2.0, "rsi14": 0.0}
    p.write_text("composite_weights: {rsi14: -1}\n")
    with pytest.raises(ValueError):
        load_algo_config(p)
    p.write_text("{}\n")
    assert load_algo_config(p)["composite_weights"] == {}


def test_shipped_composite_weights_name_real_algorithms():
    from ier.algos.config import load_algo_config
    from ier.algos.registry import all_algorithms
    from ier.algos.runner import load_all
    load_all()
    ids = {a.id for a in all_algorithms()}
    assert set(load_algo_config()["composite_weights"]) <= ids
