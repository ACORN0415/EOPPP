int __arr_4358[10];
int test_func(void) {
    int v0 = 66;
    int v1 = 72;
    int v2 = 60;
    int i;
    for (i = 0; i < 10; i++) {
        if (i > 1000) break; __arr_4358[i] = v2 + i; }
    return v0;
}
int main(void) { return test_func(); }
