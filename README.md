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

## Demo

### 循环和辅助函数

这个例子用两组输入调用 `count_even`，并在循环里多次调用 `is_even`：

```powershell
python -m tracecount --root .\examples\basic\subject .\examples\basic\run_demo.py
```

报告会列出循环相关语句行的执行次数，并显示 `count_even` 被调用 2 次、
`is_even` 被调用 6 次。

本地运行的输出摘录：

```text
8  app.py:10  for value in values:
6  app.py:5   return value % 2 == 0
6  app.py:11  if is_even(value):
6  app.py:4   is_even
2  app.py:8   count_even
```

### 递归函数

这个例子计算 `factorial(5)`，展示递归调用也会逐次计数：

```powershell
python -m tracecount --root .\examples\recursive\subject .\examples\recursive\run_demo.py
```

报告会显示 `factorial` 共进入 5 次，并列出递归分支中语句行的执行次数。

本地运行的输出摘录：

```text
5  math_ops.py:5  if value <= 1:
4  math_ops.py:7  return value * factorial(value - 1)
5  math_ops.py:4  factorial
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
