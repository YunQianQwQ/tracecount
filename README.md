# TraceCount

TraceCount 在运行 Python 测试或测试入口脚本时，统计指定源码目录里的：

- 每条语句所在源码行的执行次数；
- 每个 Python 函数或方法的进入次数。

这是项目的测试驱动分析部分：结果只反映测试实际走过的路径，当前版本还
不推导静态复杂度上界。

**推荐阅读 Pre PPT**：<https://github.com/YunQianQwQ/tracecount/blob/main/slides.pdf>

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

这个例子计算 `factorial(5)` 和朴素递归版 `fibonacci(5)`，展示递归调用也会逐次计数：

```powershell
python -m tracecount --root .\examples\recursive\subject .\examples\recursive\run_demo.py
```

报告会显示 `factorial` 共进入 5 次、`fibonacci` 的递归进入次数，并列出递归分支中
语句行的执行次数。`fibonacci` 使用两个递归调用，适合观察调用次数增长得比线性递归更快。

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

## 静态执行次数分析

静态分析器不运行目标程序。它为选定函数生成 CFG，并在每个可执行语句节点插入
抽象指令 `counter += 1`，再沿 CFG 传播**具体数值区间**。分支条件会压缩变量区间，
汇合时取区间并集的包络。`while` 循环不变量使用加宽与变窄求解；有限数值输入上的
循环次数由区间状态转移估计。直接调用本文件中的函数时，会把被调函数 CFG 的 counter
一并计入，递归也按普通调用和参数区间处理，不按函数名做特判。

`--size` 把入口函数第一个位置参数设为一个具体整数。`--input` 可以为任意位置参数给出整数或闭区间；
同一个参数的 `--input` 选项可以重复使用来指定多个参数，未提供的参数保持未知。例如，
函数签名为 `count(rows, cols)` 时，可以这样输入：

```powershell
python -m tracecount.static_analysis .\examples\nested_loops\subject\workloads.py --function count_rectangle --input rows=2:4 --input cols=3
```

也可以用 `--size` 给第一个参数赋确切值，再用 `--input` 指定其他参数：

```powershell
python -m tracecount.static_analysis .\examples\nested_loops\subject\workloads.py --function count_rectangle --size 10 --input cols=20
```

结果是一个数值区间，不是关于 `n` 的公式。一个可直接运行的例子：

```powershell
python -m tracecount.static_analysis .\examples\nested_loops\subject\workloads.py --function count_triples --size 5
```

这会得到 counter `313`。如果要看 CFG，可以加 `--dot .\count_triples.cfg.dot`。

嵌套 `while` 与 counter 的传播：

```powershell
python -m tracecount.static_analysis .\examples\nested_loops\subject\workloads.py --function count_with_while --size 50
```

递归函数调用按参数的数值区间继续分析：

```powershell
python -m tracecount.static_analysis .\examples\recursive\subject\math_ops.py --function fibonacci --size 5
```

目前区间域会处理 `range`、简单数值 `while`、分支、同文件 helper call 和可由具体参数
推进到基例的递归。比如 `number > 0` 且循环体执行 `number //= 10` 时，会按实际区间值
推进到 0：

```powershell
python -m tracecount.static_analysis .\examples\loop_calls\subject\workloads.py --function digit_sum --size 100
```

抽象域操作集中在 [static_domains.py](tracecount/static_domains.py)：CFG 数据流只依赖环境的
赋值、条件假设、汇合、加宽、变窄和变量取值接口。因此后续可以接入八边形或凸多面体域，
让分析器保留 `i < n` 这类变量间关系；当前内置的是非关系型区间域，尚未接入外部多面体库。
复杂表达式、互递归、输入无界的循环，以及复杂 `break` / `continue` 仍可能得到无界结果。

### 符号公式版本

如果希望得到关于输入规模的公式 `f(n)`，使用独立的符号接口。它使用 SymPy，先安装可选依赖：

```powershell
python -m pip install -e ".[symbolic]"
```

接口是 `tracecount.symbolic_analysis`，与上面的数值区间接口 `tracecount.static_analysis` 分开：

```powershell
python -m tracecount.symbolic_analysis .\examples\nested_loops\subject\workloads.py --function count_triples
python -m tracecount.symbolic_analysis .\examples\nested_loops\subject\workloads.py --function count_rectangle
python -m tracecount.symbolic_analysis .\examples\nested_loops\subject\workloads.py --function count_with_while
python -m tracecount.symbolic_analysis .\examples\recursive\subject\math_ops.py --function factorial
python -m tracecount.symbolic_analysis .\examples\recursive\subject\math_ops.py --function fibonacci
python -m tracecount.symbolic_analysis .\examples\loop_calls\subject\workloads.py --function digit_sum
```

默认把第一个参数记为 `n`，其余参数保留各自的参数名；可以用 `--variable m` 改第一个符号名。
例如三重循环会输出 `2*n**3 + 2*n**2 + 2*n + 3`，`count_rectangle` 会输出
`2*cols*n + 2*n + 3`，`count_with_while` 会输出 `3*n + 4`。
单分支递归的 factorial 可得到精确分段公式；多分支递归（如 Fibonacci）和每轮整除的
`digit_sum` 会输出保守上界。

符号公式版支持的程序形状较少：目前重点是单位步长 `range`、简单单位步长 `while`、
`number //= 常数` 的粗略循环上界、结构化分支和简单自递归。它只统计被选函数自身 CFG，不把普通 helper 函数体纳入总数；
无法处理的控制流会显示 `unknown`。因此具体输入值/区间用数值版，想看 `f(n)` 形式时用符号版。

## 计数方式与边界

语句次数来自 Python 的行跟踪事件，并按源码行汇总；循环回到循环头时会再次
计数，`for` 和 `while` 的次数包含退出循环时的最后一次检查。同一物理行写了
多条语句时，当前版本会把它们合并。函数次数统计进入
Python 函数或方法的次数，不包括 C 实现的内置函数。

`--root` 应指向待分析的源码目录；目录之外的测试框架和库代码会被忽略。
未被测试执行到的分支不会出现在报告里。线程中的代码和子进程也不在当前
版本的统计范围内。

## 后续方向

下一步可以为数值区间分析接入关系型抽象域，并继续扩大符号公式版可识别的 CFG 结构。
