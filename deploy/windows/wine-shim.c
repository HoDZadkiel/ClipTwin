/* 只在 Linux 上用 Wine 打包時使用，不會進安裝檔。Wine 9 的 ucrtbase 沒有複數函式，numpy 載入時會中止。*/
#include <complex.h>
typedef struct{double r,i;}D;typedef struct{float r,i;}F;
static double complex d(D a){return __builtin_complex(a.r,a.i);} static float complex f(F a){return __builtin_complex(a.r,a.i);}
static D D_(double complex z){D q={__real__ z,__imag__ z};return q;} static F F_(float complex z){F q={__real__ z,__imag__ z};return q;}
D my_cexp(D a){return D_(cexp(d(a)));}
D my_cexpl(D a){return D_(cexp(d(a)));}
F my_cexpf(F a){return F_(cexpf(f(a)));}
D my_ccos(D a){return D_(ccos(d(a)));}
D my_ccosl(D a){return D_(ccos(d(a)));}
F my_ccosf(F a){return F_(ccosf(f(a)));}
D my_ccosh(D a){return D_(ccosh(d(a)));}
D my_ccoshl(D a){return D_(ccosh(d(a)));}
F my_ccoshf(F a){return F_(ccoshf(f(a)));}
D my_csin(D a){return D_(csin(d(a)));}
D my_csinl(D a){return D_(csin(d(a)));}
F my_csinf(F a){return F_(csinf(f(a)));}
D my_csinh(D a){return D_(csinh(d(a)));}
D my_csinhl(D a){return D_(csinh(d(a)));}
F my_csinhf(F a){return F_(csinhf(f(a)));}
D my_ctan(D a){return D_(ctan(d(a)));}
D my_ctanl(D a){return D_(ctan(d(a)));}
F my_ctanf(F a){return F_(ctanf(f(a)));}
D my_ctanh(D a){return D_(ctanh(d(a)));}
D my_ctanhl(D a){return D_(ctanh(d(a)));}
F my_ctanhf(F a){return F_(ctanhf(f(a)));}
double my_cabs(D a){return cabs(d(a));}
double my_cabsl(D a){return cabs(d(a));}
float my_cabsf(F a){return cabsf(f(a));}
double my_carg(D a){return carg(d(a));}
double my_cargl(D a){return carg(d(a));}
float my_cargf(F a){return cargf(f(a));}
double my_creal(D a){return creal(d(a));}
double my_creall(D a){return creal(d(a));}
float my_crealf(F a){return crealf(f(a));}
double my_cimag(D a){return cimag(d(a));}
double my_cimagl(D a){return cimag(d(a));}
float my_cimagf(F a){return cimagf(f(a));}
D my_cpow(D a,D b){return D_(cpow(d(a),d(b)));}
D my_cpowl(D a,D b){return D_(cpow(d(a),d(b)));}
F my_cpowf(F a,F b){return F_(cpowf(f(a),f(b)));}