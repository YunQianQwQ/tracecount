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

### 二重和三重循环

这个例子用输入规模 3 分别运行二重循环和三重循环，最内层语句应分别执行
`3² = 9` 次和 `3³ = 27` 次：

```powershell
python -m tracecount --root .\examples\nested_loops\subject .\examples\nested_loops\run_demo.py
```

输出摘录：

```text
27  workloads.py:17  visits += 1
9   workloads.py:8   visits += 1
1   workloads.py:4   count_pairs
1   workloads.py:12  count_triples
```

### 循环调用循环函数

外层循环逐个处理数字，每轮调用 `digit_sum`；`digit_sum` 内部又按位循环。这个
例子能同时看到外层语句、函数调用次数和被调函数里的循环次数：

```powershell
python -m tracecount --root .\examples\loop_calls\subject .\examples\loop_calls\run_demo.py
```

输出摘录：

```text
9  workloads.py:6   while number > 0:
6  workloads.py:7   total += number % 10
4  workloads.py:14  for value in values:
3  workloads.py:15  total += digit_sum(value)
3  workloads.py:4   digit_sum
1  workloads.py:12  total_digit_sum
```

## 线段树测试集

测试对象是 [workloads.py](examples/segment_tree/subject/workloads.py)：维护区间和，
支持区间乘、区间加和区间求和。这里使用三组固定随机种子的 `n=50` 输入，操作数
分别为 120、240、600；包含全区间、单点、前后缀和重叠区间等访问模式。

重新生成输入和暴力参考答案：

```powershell
python .\examples\segment_tree\generate_cases.py
```

逐组比较线段树程序输出和暴力参考答案：

```powershell
python .\examples\segment_tree\check_cases.py
```

把三组输入放在一次 TraceCount 会话中统计：

```powershell
python -m tracecount --root .\examples\segment_tree\subject .\examples\segment_tree\run_all_cases.py
```

本地汇总结果中，`main` 进入 3 次，`build` 进入 297 次，`update` 进入 5,835
次，`query` 进入 2,251 次，`push_down` 进入 5,228 次，`apply` 进入 6,809 次。
这些是三组输入的动态总计，不代表静态复杂度上界。

## 计数方式与边界

语句次数来自 Python 的行跟踪事件，并按源码行汇总；循环回到循环头时会再次
计数，`for` 和 `while` 的次数包含退出循环时的最后一次检查。同一物理行写了
多条语句时，当前版本会把它们合并。函数次数统计进入
Python 函数或方法的次数，不包括 C 实现的内置函数。

`--root` 应指向待分析的源码目录；目录之外的测试框架和库代码会被忽略。
未被测试执行到的分支不会出现在报告里。线程中的代码和子进程也不在当前
版本的统计范围内。

## 后续方向

下一步计划加入基于 CFG 的静态资源分析，推导符号化执行次数上界，并和这里
的测试运行计数对照。
