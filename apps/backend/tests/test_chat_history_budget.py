from nexus.intelligence import ChatTurn, fit_history


def turns(count, size=1000):
    return [
        ChatTurn(user=str(i) * size, assistant="a" * size)
        for i in range(count)
    ]


def test_keeps_everything_that_fits():
    history = turns(8, 10)
    assert fit_history(history, 4096, 1024, 0) == history


def test_drops_oldest_first():
    history = turns(8)
    assert fit_history(history, 4096, 1024, 2000) == history[-3:]


def test_no_room_means_no_history():
    assert fit_history(turns(2), 2048, 1024, 4000) == []


def test_empty_history():
    assert fit_history([], 4096, 1024, 0) == []


def test_output_reservation():
    assert fit_history(turns(1), 1024, 1024, 0) == []
