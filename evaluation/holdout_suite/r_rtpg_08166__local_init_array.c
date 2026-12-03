int test_func(void) {
    int lr[2] = {1, 2}; int mlr = 0;
    int v0 = 66;
    int v1 = 36;
    int v2 = 63;
    int v3 = 79;
    int i;
    
    mlr = lr[1];
    for (i = 0; i < 8; i++) {
        v2 = v2 + v0;
    }
    return v0;
}
int main(void) { return test_func(); }
