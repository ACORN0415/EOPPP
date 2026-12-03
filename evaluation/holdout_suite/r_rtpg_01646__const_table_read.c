int __arr_1646[10];
const int mtab[2] = {1, 2};
int test_func(void) {
    int mr = 0;
    int v0 = 5;
    int v1 = 46;
    int v2 = 24;
    int v3 = 25;
    int i;
    
    mr = mtab[1];
    for (i = 0; i < 10; i++) { __arr_1646[i] = v0 + i; }
    v1 = v1 * 6;
    return v0;
}
int main(void) { return test_func(); }
