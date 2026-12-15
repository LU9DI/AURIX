from stats import average


def test_average():
    assert average([2, 4]) == 3.0
    assert average([1, 2, 3]) == 2.0
