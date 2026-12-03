int test_func(void) {
    int v0 = 27;
    int v1 = 15;
    int v2 = 12;
    int i;
    if (v2 > v1) { v2 = v1; }
    i = 0; while (i < 7) {
        v1 = v1 + v2;
        i++;
    }
    v1 = v1 * 7;
    v2 = 11;
    return v0;
}
int main(void) { return test_func(); }
