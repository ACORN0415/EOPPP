int test_func(void) {
    int v0 = 65;
    int v1 = 6;
    int v2 = 4;
    int v3 = 61;
    int i;
    v2 = 33;
    v3 = v3 * 8;
    i = 0; while (i < 8) {
        v1 = v1 + v2;
        i++;
    }
    if (v0 > v0) { v0 = v0; }
    return v0;
}
int main(void) { return test_func(); }
