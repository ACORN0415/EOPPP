int A[10];
int B[10];

int test_func(void) {
    int v0 = 25;
    int v1 = 15;
    int i;
    static const int K = 3;
    for (i = 0; i < 10; i++) { A[i] = v1 + i; B[i] = i + K; }
    
    return v0;
}
int main(void) { return test_func(); }
