// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int md0 = 0;
    int tmp, i;
    
    while (0) { md0 = 1; }
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

