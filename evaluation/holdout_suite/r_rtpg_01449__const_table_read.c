int __arr_1449[10];
const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 94;
    int v1 = 68;
    int v2 = 66;
    int v3 = 20;
    int v4 = 99;
    int v5 = 48;
    int v6 = 100;
    int i;
    if (v1 > v2) { v1 = v2; }
    v1 = 68;
    
    mr = mtab[1];
    for (i = 0; i < 10; i++) { __arr_1449[i] = v1 + i; }
    return v0;
}
int main(void) { return test_func(); }
