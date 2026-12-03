int test_func(void) {
    int v0 = 95;
    int v1 = 89;
    int v2 = 13;
    int v3 = 87;
    int v4 = 45;
    int i;
    v3 = 45;
    i = 0; while (i < 13) {
        v0 = v0 + v4;
        i++;
    }
    v3 = v3 - v2;
    return v0;
}
int main(void) { return test_func(); }
