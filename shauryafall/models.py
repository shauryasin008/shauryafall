"""The Claude models that can read the screen, and how hard each may think."""

# id, name, family. Newest first. All of them accept screenshots.
MODELS = [
    ("claude-opus-5-6", "Opus 5.6", "Opus: smartest, uses the most"),
    ("claude-opus-5-5", "Opus 5.5", "Opus: smartest, uses the most"),
    ("claude-opus-5", "Opus 5", "Opus: smartest, uses the most"),
    ("claude-opus-4-8", "Opus 4.8", "Opus: smartest, uses the most"),
    ("claude-opus-4-7", "Opus 4.7", "Opus: smartest, uses the most"),
    ("claude-opus-4-6", "Opus 4.6", "Opus: smartest, uses the most"),
    ("claude-sonnet-5-6", "Sonnet 5.6", "Sonnet: balanced"),
    ("claude-sonnet-5-5", "Sonnet 5.5", "Sonnet: balanced"),
    ("claude-sonnet-5", "Sonnet 5", "Sonnet: balanced"),
    ("claude-sonnet-4-6", "Sonnet 4.6", "Sonnet: balanced"),
    ("claude-haiku-5-5", "Haiku 5.5", "Haiku: uses the least"),
    ("claude-haiku-4-5", "Haiku 4.5", "Haiku: uses the least"),
]
EFFORTS = [
    ("low", "Low: fastest, saves the most tokens"),
    ("medium", "Medium"),
    ("high", "High"),
    ("xhigh", "Extra high"),
    ("max", "Max: slowest, uses the most tokens"),
]
# Settings from before the menu listed exact versions.
OLD = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}


def model_name(model):
    return next((n for i, n, _ in MODELS if i == model), model)


def efforts(model):
    """The effort levels this model accepts; none for Haiku 4.5."""
    if model == "claude-haiku-4-5":
        return []
    return [e for e, _ in EFFORTS if e != "xhigh" or model not in ("claude-opus-4-6", "claude-sonnet-4-6")]


def effort_for(model, effort):
    """The chosen effort, or the nearest lower one the model accepts, or None."""
    ok = efforts(model)
    order = [e for e, _ in EFFORTS]
    top = order.index(effort) if effort in order else 0
    return next((e for e in reversed(order[:top + 1]) if e in ok), None)
