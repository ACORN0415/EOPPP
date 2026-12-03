int test_func(void) {
    int v0 = 28;
    int v1 = 90;
    int v2 = 2;
    int i;
    if (v0 > v1) { v0 = v1; }
    v1 = v1 * 5;
    i = 0; while (i < 5) {
        v0 = v0 + v2;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
