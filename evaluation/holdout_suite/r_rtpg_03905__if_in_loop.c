int test_func(void) {
    int mq = 0;
    int v0 = 33;
    int v1 = 40;
    int v2 = 75;
    int i;
    for (i = 0; i < 18; i++) {
        if (i > 2) { mq = mq + 1; }
        v0 = v0 + v2;
    }
    if (v2 > v2) { v2 = v2; }
    return v0;
}
int main(void) { return test_func(); }
