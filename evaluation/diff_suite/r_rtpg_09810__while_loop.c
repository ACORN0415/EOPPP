int test_func(void) {
    int v0 = 12;
    int v1 = 10;
    int v2 = 35;
    int v3 = 53;
    int i;
    if (v1 > v2) { v1 = v2; }
    i = 0; while (i < 14) {
        v2 = v2 + v1;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
