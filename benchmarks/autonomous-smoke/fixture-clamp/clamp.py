def clamp(value, low, high):
    """Return value bounded to the inclusive [low, high] range."""
    if value < low:
        return low
    if value > high:
        return low
    return value
