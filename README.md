# TraceCount

TraceCount 在运行 Python 测试或测试入口脚本时，统计指定源码目录里的：

- 每条语句所在源码行的执行次数；
- 每个 Python 函数或方法的进入次数。

这是项目的测试驱动分析部分：结果只反映测试实际走过的路径，当前版本还
不推导静态复杂度上界。

## 快速开始

从项目目录运行测试入口脚本，只统计 `src` 下的代码：

```powershell
python -m tracecount --root .\src .\run_tests.py
```

`run_tests.py` 可以是调用 `unittest`、`pytest` 或其他测试框架的普通 Python
脚本。TraceCount 在同一个 Python 进程中运行它，因此测试导入的 Python 源码
也能被统计。

安装到当前 Python 环境后，也可以使用命令行入口：

```powershell
python -m pip install -e .
tracecount --root .\src .\run_tests.py
```

## 计数方式与边界

语句次数来自 Python 的行跟踪事件，并按源码行汇总；循环回到循环头时会再次
计数。同一物理行写了多条语句时，当前版本会把它们合并。函数次数统计进入
Python 函数或方法的次数，不包括 C 实现的内置函数。

`--root` 应指向待分析的源码目录；目录之外的测试框架和库代码会被忽略。
未被测试执行到的分支不会出现在报告里。线程中的代码和子进程也不在当前
版本的统计范围内。

## 后续方向

下一步计划加入基于 CFG 的静态资源分析，推导符号化执行次数上界，并和这里
的测试运行计数对照。
