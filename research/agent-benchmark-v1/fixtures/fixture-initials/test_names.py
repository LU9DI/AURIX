from names import initials


def test_initials():
    assert initials("ana") == "A"
    assert initials("bob") == "B"
