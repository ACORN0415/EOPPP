// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int la[4];
    int tmp, i;
    for (i = 0; i < 32; i++) {
        la[0] = i;
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

