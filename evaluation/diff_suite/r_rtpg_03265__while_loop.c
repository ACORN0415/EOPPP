int test_func(void) {
    int v0 = 97;
    int v1 = 10;
    int v2 = 91;
    int i;
    v0 = v0 - v2;
    i = 0; while (i < 7) {
        v2 = v2 + v2;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
