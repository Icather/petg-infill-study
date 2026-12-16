// Directional fourth-moment term. The first kernel supplies unscaled isotropic forces.
extern "C" {
__constant__ float GF[8*8*3];
__constant__ double GD[8*8*3];
}
template<class T> __device__ void add_action(
    const T* __restrict__ u,const T* __restrict__ mom,T* __restrict__ out,
    const T* __restrict__ G,int sx,int sy,int n,int masked,int stride,T base){
    int i=blockDim.x*blockIdx.x+threadIdx.x;
    if(i>=n)return;
    int x=i%sx;
    if(masked&&(x==0||x+1==sx))return;
    int y=(i/sx)%sy,z=i/(sx*sy),sw=sx+1,ww=sw*(sy+1);
    int e=x+1+sw*(y+1)+ww*(z+1);
    T fx=0,fy=0,gx=0,gy=0;
    T ax=u[i],ay=u[i+n],bx=u[i+3*n],by=u[i+4*n];
    #pragma unroll 1
    for(int a=0;a<8;a++){
        int ia=a&1,ja=(a>>1)&1,ka=(a>>2)&1;
        int h=e-ia-ja*sw-ka*ww;
        T A=mom[h], F=mom[h+4*stride];
        if(A+F==0)continue;
        T B=mom[h+stride], C=mom[h+2*stride], D=mom[h+3*stride];
        int o=i-ia-ja*sx-ka*sx*sy;
        #pragma unroll
        for(int k=0;k<8;k++){
            int j=o+(k&1)+((k>>1)&1)*sx+((k>>2)&1)*sx*sy;
            const T* t=G+3*(8*a+k);
            T xx=t[0]*A+t[1]*B+t[2]*C;
            T xy=t[0]*B+t[1]*C+t[2]*D;
            T yy=t[0]*C+t[1]*D+t[2]*F;
            T dx=u[j]-ax,dy=u[j+n]-ay;
            fx+=xx*dx+xy*dy; fy+=xy*dx+yy*dy;
            dx=u[j+3*n]-bx; dy=u[j+4*n]-by;
            gx+=xx*dx+xy*dy; gy+=xy*dx+yy*dy;
        }
    }
    out[i]=base*out[i]+fx;
    out[i+n]=base*out[i+n]+fy;
    out[i+2*n]*=base;
    out[i+3*n]=base*out[i+3*n]+gx;
    out[i+4*n]=base*out[i+4*n]+gy;
    out[i+5*n]*=base;
}
extern "C" __global__ void plus32(const float* u, const float* m, float* out, int sx, int sy, int n, int masked, int stride, float b){
    add_action<float>(u,m,out,GF,sx,sy,n,masked,stride,b);
}
extern "C" __global__ void plus64(const double* u, const double* m, double* out, int sx, int sy, int n, int masked, int stride, double b){
    add_action<double>(u,m,out,GD,sx,sy,n,masked,stride,b);
}

