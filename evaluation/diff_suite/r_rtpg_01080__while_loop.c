int test_func(void) {
    int v0 = 48;
    int v1 = 51;
    int v2 = 56;
    int i;
    i = 0; while (i < 9) {
        v1 = v1 + v0;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
