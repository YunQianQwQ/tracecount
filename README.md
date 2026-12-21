# TraceCount

TraceCount runs a Python test or test-runner script and reports two dynamic
counts for code beneath a chosen source directory:

- how many times each statement line was executed;
- how many times each Python function or method was entered.

This is the first, test-based part of a planned program resource analysis tool.
It reports observed executions on the paths exercised by the supplied tests; it
does not yet infer a static complexity bound.

## Quick start

From the project directory, run a test script while counting only your source
tree:

```powershell
python -m tracecount --root .\src .\run_tests.py
```

`run_tests.py` can be a normal Python script that invokes `unittest`, `pytest`,
or another test runner. TraceCount runs it in the same Python process, so Python
code imported by the test script can be counted. Add `--` before script options:

```powershell
python -m tracecount --root .\src .\run_tests.py -- -q
```

To install the command in the current Python environment:

```powershell
python -m pip install -e .
tracecount --root .\src .\run_tests.py
```

## Counting model

Statement counts are collected from Python trace line events and grouped by
source line. A loop header is counted each time execution returns to that line.
Multiple statements written on the same physical line are combined. Function
counts are Python-level function-entry events; built-ins implemented in C are
not counted.

The selected `--root` should contain the source files to analyze. Test-runner
and library code outside that directory is ignored. Since this is dynamic
analysis, unexecuted branches do not appear in the report.

## Planned direction

The next step is to add a CFG-based static resource analysis that can derive
symbolic execution-count bounds and compare them with these test-run counts.
