/* Recursive calls use scalar frames; recursive tail calls reuse a frame. */
static int sum_down(int n)
{
    if (n <= 0) return 0;
    int child = sum_down(n - 1);
    return n + child;
}

static int fib(int n)
{
    if (n <= 1) return n;
    int left = fib(n - 1);
    int right = fib(n - 2);
    return left + right;
}

static int odd(int n);
static int even(int n)
{
    if (n == 0) return 1;
    return odd(n - 1);
}
static int odd(int n)
{
    if (n == 0) return 0;
    return even(n - 1);
}

static int swap_tail(int a, int b, int n)
{
    if (n <= 0) return a * 100 + b;
    return swap_tail(b, a, n - 1);
}

int recursive_sum(void) { return sum_down(5); }
int recursive_fib(void) { return fib(6); }
int recursive_twice(void)
{
    int a = sum_down(4);
    int b = sum_down(3);
    return a * 100 + b;
}
int mutual_tail(void) { return even(101); }
int parallel_tail_args(void) { return swap_tail(1, 2, 101); }

int main(void)
{
    recursive_sum();
    recursive_fib();
    recursive_twice();
    mutual_tail();
    parallel_tail_args();
    return 0;
}
