"""
Package entry point — enables `python -m file_sync` invocation.

This is the standard pattern for making a package executable as a module.
We use `raise SystemExit(main())` instead of `sys.exit()` because it's
cleaner for testing (pytest can catch SystemExit) and ensures the exit code
propagates correctly even when the module is imported rather than run directly.
"""

from .cli import main

raise SystemExit(main())
