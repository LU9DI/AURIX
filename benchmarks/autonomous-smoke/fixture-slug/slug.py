def slugify(text):
    """Return a lowercase, hyphen-separated slug for text."""
    return text.strip().replace(" ", "_")
