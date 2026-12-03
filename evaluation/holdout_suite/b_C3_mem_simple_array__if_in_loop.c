// BOUNDARY: simple 1D array
int arr[32]; int out[32];
void test_func(void) {
    int mq = 0;
    int tmp, i;
    for (i = 0; i < 32; i++) {
        if (i > 2) { mq = mq + 1; }
        tmp = arr[i] + 7;
        out[i] = tmp;
    }
}
int main() { test_func(); return 0; }

