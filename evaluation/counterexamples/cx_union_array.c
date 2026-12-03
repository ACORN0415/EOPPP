union U {int x;}; int f(void){ union U a[2]; a[0].x=3; return a[0].x; }
int main(void){return f();}
