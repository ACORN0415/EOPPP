/*
 * eoppp_kernels.c — v1.0 DSP kernel suite
 *
 * Each kernel is a single-loop integer function that the v1.0 compiler maps
 * faithfully onto EOPPP (one GPC init slot + one op slot per function).
 * Arrays are streamed through the A-bank in loop-index order.
 *
 *   fir8        8-tap FIR            MAC pipeline, 1-level reduction tree
 *   fir16       16-tap FIR           MAC pipeline, 2-level reduction tree
 *   prefix_sum  running sum          stream in -> loop-carried accumulator -> stream out
 *   first_diff  first difference     stream in, one-sample delay, subtraction
 *   moving_sum4 4-sample moving sum  stream in, 3-sample delay line, 4-input add
 *
 * Fibonacci (control flow) and the 30-tap FIR are in eoppp_test.c.
 */

int x8[32]  = {0x8000, 0, };
long long int y8[32]  = {0, };
int x16[32] = {0x8000, 0, };
long long int y16[32] = {0, };
int ps_in[32];
int ps_out[32];
int fd_in[32];
int fd_out[32];
int ms_in[32];
int ms_out[32];

void fir8(void)
{
    int msw = 1;
    int i;
    long long int xv0, xv1, xv2, xv3, xv4, xv5, xv6, xv7;
    int h0, h1, h2, h3, h4, h5, h6, h7;

    xv0 = 0; xv1 = 0; xv2 = 0; xv3 = 0; xv4 = 0; xv5 = 0; xv6 = 0; xv7 = 0;
    h0 = 0x00010000; h1 = 0x00020000; h2 = 0x00030000; h3 = 0x00040000;
    h4 = 0x00040000; h5 = 0x00030000; h6 = 0x00020000; h7 = 0x00010000;

    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 32; i++) {
        xv7 = xv6; xv6 = xv5; xv5 = xv4; xv4 = xv3;
        xv3 = xv2; xv2 = xv1; xv1 = xv0;
        xv0 = x8[i];
        y8[i] = ((long long int)(h0) * xv0 + (long long int)(h1) * xv1 +
                 (long long int)(h2) * xv2 + (long long int)(h3) * xv3 +
                 (long long int)(h4) * xv4 + (long long int)(h5) * xv5 +
                 (long long int)(h6) * xv6 + (long long int)(h7) * xv7) >> 31;
    }
}
int main(void) { fir8(); return 0; }
