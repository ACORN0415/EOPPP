int test_func(void) {
    int mq = 0;
    int v0 = 90;
    int v1 = 86;
    int v2 = 47;
    int i;
    v0 = 89;
    v2 = v2 + v1;
    for (i = 0; i < 6; i++) {
        if (i > 2) { mq = mq + 1; }
        v2 = v2 + v1;
    }
    if (v0 > v0) { v0 = v0; }
    return v0;
}
int main(void) { return test_func(); }
