"""
Package entry point — enables `python -m file_sync` invocation.

`raise SystemExit(main())` rather than `sys.exit(main())`: both work, but the
former keeps the exit path a plain expression that a test can catch without
patching anything.

The `__name__` guard is not optional here. Without it, merely importing this
module runs a sync — and this tool deletes files. Anything that imports for
introspection rather than execution (pydoc, a coverage collector, an editor's
symbol indexer) would mirror and prune a directory as a side effect.
"""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
