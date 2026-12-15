from slug import slugify


def test_slugify_lowercases_and_hyphenates():
    assert slugify("Hello World") == "hello-world"


def test_slugify_strips_surrounding_space():
    assert slugify("  Aurix Agent  ") == "aurix-agent"
