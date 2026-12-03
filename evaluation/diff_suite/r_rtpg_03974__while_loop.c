int test_func(void) {
    int v0 = 55;
    int v1 = 72;
    int v2 = 75;
    int i;
    i = 0; while (i < 17) {
        v2 = v2 + v2;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
