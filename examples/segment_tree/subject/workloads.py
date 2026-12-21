import sys

input = sys.stdin.readline


def main():
    n, m, mod = map(int, input().split())
    nums = [0] + list(map(int, input().split()))

    size = 4 * n + 5

    # tree[p]：节点 p 对应区间的元素和，对 mod 取模
    tree = [0] * size

    # 懒标记：尚未传给孩子的变换
    # x -> x * lazy_mul[p] + lazy_add[p]
    lazy_mul = [1] * size
    lazy_add = [0] * size

    def push_up(p):
        """用两个孩子的区间和更新父节点"""
        tree[p] = (tree[p * 2] + tree[p * 2 + 1]) % mod

    def build(p, left, right):
        """根据初始数列建树"""
        if left == right:
            tree[p] = nums[left] % mod
            return

        mid = (left + right) // 2

        build(p * 2, left, mid)
        build(p * 2 + 1, mid + 1, right)

        push_up(p)

    def apply(p, left, right, mul, add):
        """
        对当前节点整个区间实施新变换：
        每个数 x -> x * mul + add
        """
        length = right - left + 1

        # 每个数都乘 mul，再各加 add
        tree[p] = (tree[p] * mul + length * add) % mod

        # 将新操作合并到旧懒标记之后
        lazy_mul[p] = lazy_mul[p] * mul % mod
        lazy_add[p] = (lazy_add[p] * mul + add) % mod

    def push_down(p, left, right):
        """把当前节点的懒标记传给两个孩子"""
        if left == right:
            return

        # 没有待传递的操作
        if lazy_mul[p] == 1 and lazy_add[p] == 0:
            return

        mid = (left + right) // 2
        mul = lazy_mul[p]
        add = lazy_add[p]

        apply(p * 2, left, mid, mul, add)
        apply(p * 2 + 1, mid + 1, right, mul, add)

        # 已传递给孩子，恢复为恒等变换
        lazy_mul[p] = 1
        lazy_add[p] = 0

    def update(p, left, right, ql, qr, mul, add):
        """
        对目标区间 [ql, qr] 中的每个数：
        x -> x * mul + add
        """

        # 当前节点的区间完全包含在目标区间中
        if ql <= left and right <= qr:
            apply(p, left, right, mul, add)
            return

        # 访问孩子之前，先传递历史操作
        push_down(p, left, right)

        mid = (left + right) // 2

        if ql <= mid:
            update(p * 2, left, mid, ql, qr, mul, add)

        if qr > mid:
            update(p * 2 + 1, mid + 1, right,
                   ql, qr, mul, add)

        # 孩子的值发生变化，更新父节点
        push_up(p)

    def query(p, left, right, ql, qr):
        """查询目标区间 [ql, qr] 的元素和"""

        # 完全覆盖，直接返回当前区间和
        if ql <= left and right <= qr:
            return tree[p]

        push_down(p, left, right)

        mid = (left + right) // 2
        result = 0

        if ql <= mid:
            result += query(p * 2, left, mid, ql, qr)

        if qr > mid:
            result += query(p * 2 + 1, mid + 1, right,
                            ql, qr)

        return result % mod

    # 初始数组不一定为 0，需要建树
    build(1, 1, n)

    answers = []

    for _ in range(m):
        parts = list(map(int, input().split()))
        operation, x, y = parts[:3]

        if operation == 1:
            k = parts[3] % mod
            # 乘 k：x -> x*k + 0
            update(1, 1, n, x, y, k, 0)

        elif operation == 2:
            k = parts[3] % mod
            # 加 k：x -> x*1 + k
            update(1, 1, n, x, y, 1, k)

        else:
            answers.append(str(query(1, 1, n, x, y)))

    sys.stdout.write("\n".join(answers))


if __name__ == "__main__":
    main()