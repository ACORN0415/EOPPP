int f(void){ volatile int x=3; return x; }
int main(void){return f();}
