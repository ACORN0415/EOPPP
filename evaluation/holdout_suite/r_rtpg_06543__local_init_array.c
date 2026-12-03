int test_func(void) {
    int lr[2] = {1, 2}; int mlr = 0;
    int v0 = 63;
    int v1 = 51;
    int v2 = 35;
    int v3 = 85;
    int v4 = 8;
    int v5 = 44;
    int v6 = 22;
    int v7 = 84;
    int i;
    
    mlr = lr[1];
    for (i = 0; i < 15; i++) {
        v5 = v5 + v3;
    }
    return v0;
}
int main(void) { return test_func(); }
