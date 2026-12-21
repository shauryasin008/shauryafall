"""The Claude models offered in the menu, and how hard they may think.
Each one passed tests/models_live.py: it did spoken tasks on a real window at low effort.
Left out because they failed or were slow there: Opus 4.6, Sonnet 4.6, Haiku 5.5, Haiku 4.5."""

# id, name, family. Newest first.
MODELS = [
    ("claude-opus-5-6", "Opus 5.6", "Opus: smartest, uses more"),
    ("claude-opus-5-5", "Opus 5.5", "Opus: smartest, uses more"),
    ("claude-opus-5", "Opus 5", "Opus: smartest, uses more"),
    ("claude-opus-4-8", "Opus 4.8", "Opus: smartest, uses more"),
    ("claude-opus-4-7", "Opus 4.7", "Opus: smartest, uses more"),
    ("claude-sonnet-5-6", "Sonnet 5.6", "Sonnet: fast, uses less"),
    ("claude-sonnet-5-5", "Sonnet 5.5", "Sonnet: fast, uses less"),
    ("claude-sonnet-5", "Sonnet 5", "Sonnet: fast, uses less"),
]
EFFORTS = [
    ("low", "Low: fastest, saves the most tokens"),
    ("medium", "Medium"),
    ("high", "High"),
    ("xhigh", "Extra high"),
    ("max", "Max: slowest, uses the most tokens"),
]
DEFAULT = "claude-sonnet-5-5"


def known(model):
    """A model from the menu. Old settings such as "sonnet", or a model that was dropped, become the default."""
    if model == "opus":
        return "claude-opus-5-5"
    return model if any(model == i for i, _, _ in MODELS) else DEFAULT


def model_name(model):
    return next(n for i, n, _ in MODELS if i == known(model))


def effort_name(effort):
    return dict(EFFORTS).get(effort, "Low").split(":")[0]
