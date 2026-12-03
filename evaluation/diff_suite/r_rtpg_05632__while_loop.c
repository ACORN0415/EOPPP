int test_func(void) {
    int v0 = 72;
    int v1 = 16;
    int v2 = 80;
    int v3 = 64;
    int i;
    i = 0; while (i < 19) {
        v1 = v1 + v0;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
