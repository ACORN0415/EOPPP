int test_func(void) {
    int v0 = 55;
    int v1 = 72;
    int v2 = 75;
    int i;
    for (i = 0; i < 17; i++) {
        v2 = v2 + v2;
    }
    for (int mj = 0; mj < 2; mj++) { }
    return v0;
}
int main(void) { return test_func(); }
