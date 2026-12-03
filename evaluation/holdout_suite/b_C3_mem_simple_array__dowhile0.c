// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int mv = 0;
    int tmp, i;
    
    do { mv = 1; } while (0);
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

