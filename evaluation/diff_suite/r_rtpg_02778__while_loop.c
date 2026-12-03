int __arr_2778[10];
int test_func(void) {
    int v0 = 93;
    int v1 = 62;
    int v2 = 84;
    int i;
    i = 0; while (i < 10) { __arr_2778[i] = v0 + i;     i++;
    }
    v2 = v2 + v1;
    return v0;
}
int main(void) { return test_func(); }
