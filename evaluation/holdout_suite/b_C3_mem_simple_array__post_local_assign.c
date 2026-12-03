// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int mpa = 0;
    int tmp, i;
    for (i = 0; i < 32; i++) {
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
    mpa = 5;
}
int main() { test_func(); return 0; }

