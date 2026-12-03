int test_func(void) {
    int v0 = 49;
    int v1 = 20;
    int v2 = 22;
    int v3 = 48;
    int v4 = 4;
    int i;
    v0 = v0 + v2;
    v1 = v1 - v4;
    i = 0; while (i < 11) {
        v2 = v2 + v0;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
