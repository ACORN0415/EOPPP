int test_func(void) {
    int v0 = 46;
    int v1 = 45;
    int v2 = 80;
    int i;
    v0 = v0 - v2;
    i = 0; while (i < 16) {
        v2 = v2 + v1;
        i++;
    }
    v1 = 67;
    return v0;
}
int main(void) { return test_func(); }
