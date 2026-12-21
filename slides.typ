#import "@preview/parcio-slides:0.2.0": *
#show: parcio-theme

// #set text(font: "Garamond")
// #set text(lang: "zh")
// 
#set text(font: ("New Computer Modern", "Microsoft YaHei"), lang: "zh")
#show raw: set text(font: ("Consolas", "Microsoft YaHei"))

#title-slide(
  title: "分析程序的运行效率",
  date: [2026 年 12 月 24 日],
  author: (name: "孙培轩", mail: ""),
  extra: [
    #set text(0.825em)
    // Peking University
  ],
)

// #set page(width: 16cm, height: auto, margin: 1.5cm)

// 一条长度可控、垂直居中的水平箭头
#let right-arrow(
  length: 2.2cm,
  color: black,
  thickness: 0.05cm,
  head-width: 0.24cm,
  head-height: 0.28cm,
) = polygon(
  fill: color,
  (0cm, (head-height - thickness) / 2),
  (length - head-width, (head-height - thickness) / 2),
  (length - head-width, 0cm),
  (length, head-height / 2),
  (length - head-width, head-height),
  (length - head-width, (head-height + thickness) / 2),
  (0cm, (head-height + thickness) / 2),
)

#slide(title: "优化运行效率")[
  - 要优化一个程序的运行效率，通常应该先看哪个部分是运行时间的瓶颈，对最慢的一部分进行优化。
  - 如果能对程序做一些分析，自动得到哪些部分的执行次数比较多，并且报告这里可能是复杂度的瓶颈，就可以简化这些任务。
]

#slide(title: "停机问题")[
  - 分析程序的时间复杂度当然是不弱于停机问题的，所以我们也只能做近似
]

#slide(title: "基于测试的方法")[
  - 最简单的方法是：直接跑一遍代码，然后看看哪里运行的次数最多
  - 实现了一个代码，可以跑动态测试，运行效果如下
  #grid(
  columns: (0.5fr, 0.5fr),
  gutter: 0.2em,
  // image("assets/code.png", width: 70%),
  image("assets/image-1.png",width:70%),
  image("assets/image.png", width: 90%),
)
]

#slide(title: "基于测试的方法")[
  - 我也测试了稍微大一点的代码，用 $n=600$ 的数据测试了一个线段树的实现

  #image("assets/image-2.png")
]

#slide(title: "基于分析的方法")[
  - 实际跑一遍代码可能会比较慢，能不能直接做静态的分析呢
  - 例如，我们该怎么分析出来一个两重循环（循环上界固定为 $n=100$）会执行 $n^2$ 次呢
  - 可以在循环内部加一个 `counter`，每次执行到的时候进行 `counter++`，那么问题变成对 `counter` 进行区间分析

  #figure(
  grid(
    columns: (1fr, auto, 1fr),
    column-gutter: 1em,
    align: horizon,
    image("assets/image-3.png"),
    // image("left.png", width: 100%),
    right-arrow(length: 2.2cm),
    image("assets/image-4.png")
    // image("right.png", width: 100%),
    ),
  // caption: [从左图到右图的处理流程。],
  )
]

#slide(title: "转化为区间分析")[
  - 一般的程序也是类似的：在控制流图的每个节点上都标注一个 `counter++` 的语句，然后进行分析。
  - 如果想要分析某个函数消耗的时间 / 执行次数，可以设置单独的变量 `counter_f` 来分析 $f$ 的执行次数
  - 同时也可以分析某个函数的调用次数
]

#slide(title: "运行效果")[
  
  #figure(
  grid(
    columns: (1fr, 1fr),
    gutter: 1em,
    image("assets/image-10.png"),
    image("assets/image-12.png"),
    image("assets/image-11.png"),
    image("assets/image-13.png")
  )
  )
]

#slide(title: "分析时间复杂度")[
  - 现在我们做出来的是：给出输入的具体值，然后做区间分析，得到运行次数的估计。
  - 能不能把 $n$ 看作变量，得到运行次数和 $n$ 的关系 $f(n)$ 呢
  - 那么区间分析的上下界可能会变成一个 $[f(n),g(n)]$ 的形式；变量的个数也不一定是一个，可能和输入的很多部分相关。
  - 或许有一些办法，例如对于两重循环的例子，可以用类似 Hoare Logic 的方式证明总有 $"counter"=i times n+j$，寻找到合适的中间条件，最后得到 $"counter"=n^2$
  - 在 $n$ 为定值的时候，这个关系属于一个凸多面体关系，但把 $n$ 看作变量该怎么找到这样的关系是一个问题
]

#slide(title: "分析时间复杂度")[
  - 实现了一个代码，针对一些（特别）简单的循环递归能够做出朴素的分析

  #figure(
  grid(
    columns: (1fr, 1fr),
    gutter: 1em,
    image("assets/image-8.png", width: 70%),
    image("assets/image-9.png",width:50%),
    image("assets/image-5.png", width: 90%),
    image("assets/image-6.png", width: 75%),
  ),
)

]

#slide(title: "Thank you for listening")[
  谢谢大家。
]