# Budget tracker: working rules
- Standard library only. Tests are `unittest` (`python3 -m unittest -q`). Keep the existing tests passing.
- Work only inside your own git worktree. Commit your work on your own branch with a clear message; never touch `main` or other worktrees.
- The CLI is `python3 budget.py <command>`. Keep each new feature in its own small functions plus tests in `test_budget.py`.
