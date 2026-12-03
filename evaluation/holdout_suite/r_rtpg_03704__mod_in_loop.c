int test_func(void) {
    int mq2 = 0;
    int v0 = 96;
    int v1 = 85;
    int v2 = 67;
    int i;
    for (i = 0; i < 15; i++) {
        mq2 = i % 2;
        v1 = v1 + v2;
    }
    v1 = v1 - v2;
    v1 = v1 + v0;
    v1 = v1 * 6;
    return v0;
}
int main(void) { return test_func(); }
