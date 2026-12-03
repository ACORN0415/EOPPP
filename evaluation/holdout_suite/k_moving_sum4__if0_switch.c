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

void moving_sum4(void)
{
    int msw = 1;
    int x1 = 0, x2 = 0, x3 = 0;
    int i;
    
    if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }
    for (i = 0; i < 32; i++) {
        ms_out[i] = ms_in[i] + x1 + x2 + x3;
        x3 = x2;
        x2 = x1;
        x1 = ms_in[i];
    }
}
int main(void) { moving_sum4(); return 0; }
