int test_func(void) {
    int v0 = 56;
    int v1 = 17;
    int v2 = 56;
    int v3 = 86;
    int v4 = 72;
    int i;
    i = 0; while (i < 19) {
        v2 = v2 + v1;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
