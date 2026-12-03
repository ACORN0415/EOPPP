int test_func(void) {
    int mq = 0;
    int v0 = 5;
    int v1 = 27;
    int v2 = 49;
    int v3 = 31;
    int i;
    for (i = 0; i < 17; i++) {
        if (i > 2) { mq = mq + 1; }
        v2 = v2 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
