int test_func(void) {
    int mq = 0;
    int v0 = 40;
    int v1 = 94;
    int v2 = 72;
    int i;
    for (i = 0; i < 9; i++) {
        if (i > 2) { mq = mq + 1; }
        v2 = v2 + v2;
    }
    return v0;
}
int main(void) { return test_func(); }
