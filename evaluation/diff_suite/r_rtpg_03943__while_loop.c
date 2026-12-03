int test_func(void) {
    int v0 = 85;
    int v1 = 96;
    int v2 = 6;
    int i;
    v1 = v1 * 9;
    i = 0; while (i < 14) {
        v1 = v1 + v0;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
