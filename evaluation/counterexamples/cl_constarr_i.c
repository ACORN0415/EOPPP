int A[10];
int B[10];
const int T[4] = {1,2,3,4};
int test_func(void) {
    int v0 = 25;
    int v1 = 15;
    int i;
    
    for (i = 0; i < 10; i++) { A[i] = v1 + i; B[i] = T[i % 4]; }
    
    return v0;
}
int main(void) { return test_func(); }
