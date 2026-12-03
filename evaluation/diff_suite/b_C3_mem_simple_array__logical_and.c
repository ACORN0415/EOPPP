// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int ma = 1; int mb2 = 2;
    int tmp, i;
    
    if (ma && mb2) { ma = 3; }
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

