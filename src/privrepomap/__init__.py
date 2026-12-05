"""privrepomap - private, offline, structural repository mapper.

No network access, no telemetry. Structural code mapping via tree-sitter
tag extraction, a persistent symbol index, a defs/refs graph, PageRank
ranking, and token-budgeted rendering, with secret redaction applied to all
output.

The heavy map engine is imported lazily so the index CLI starts fast.
"""

__all__ = ["RepoMap", "Tag", "FileReport"]
__version__ = "0.2.0"


def __getattr__(name):
    if name in __all__:
        from . import repomap

        return getattr(repomap, name)
    raise AttributeError(f"module 'privrepomap' has no attribute {name!r}")
