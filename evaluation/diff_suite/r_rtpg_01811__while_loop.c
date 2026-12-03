int test_func(void) {
    int v0 = 49;
    int v1 = 22;
    int v2 = 73;
    int i;
    i = 0; while (i < 19) {
        v0 = v0 + v1;
        i++;
    }
    return v0;
}
int main(void) { return test_func(); }
