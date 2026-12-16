// Matrix-free Q1 brick stiffness acting on two independent loads.
// End constraints are enforced by masking the returned rows in Krylov steps.
// The element row sums vanish for rigid translations, so we operate on differences.
extern "C" {
__constant__ double KD[8*8*3*3];
__constant__ float KF[8*8*3*3];
}

template <typename T>
__device__ void apply2(const T * __restrict__ u, const T * __restrict__ w,
                       T * __restrict__ out, const T * __restrict__ K,
                       int sx, int sy, int n, int onlyfree){
    int i=blockDim.x*blockIdx.x+threadIdx.x;
    if(i>=n) return;
    int x=i%sx;
    if (onlyfree && (x==0 || x+1==sx)){
        #pragma unroll
        for(int j=0;j<6;j++) out[i+n*j]=0;
        return;
    }
    int y=(i/sx)%sy, z=i/(sx*sy), xy=sx*sy, sw=sx+1, ww=sw*(sy+1);
    int e=x+1+sw*(y+1)+ww*(z+1);
    T center[6], result[6]={};
    #pragma unroll
    for (int j=0;j<6;j++) center[j]=u[i+j*n];
    #pragma unroll 1
    for(int a=0; a<8; a++){
        int ax=a&1, ay=(a>>1)&1, az=(a>>2)&1;
        T m=w[e-ax-ay*sw-az*ww];
        if(m==0) continue;
        int o=i-ax-ay*sx-az*xy;
        T f[6]={};
        #pragma unroll
        for(int b=0;b<8;b++){
            int j=o+(b&1)+((b>>1)&1)*sx+((b>>2)&1)*xy;
            const T * __restrict__ block=K+9*(a*8+b);
            #pragma unroll
            for (int q=0; q<6; q+=3){
                T dx=u[j+n*q]-center[q], dy=u[j+n*(q+1)]-center[q+1], dz=u[j+n*(q+2)]-center[q+2];
                #pragma unroll
                for(int l=0;l<3;l++) f[q+l]+=block[3*l]*dx+block[3*l+1]*dy+block[3*l+2]*dz;
            }
        }
        #pragma unroll
        for(int l=0;l<6;l++) result[l]+=m*f[l];
    }
    #pragma unroll
    for(int j=0;j<6;j++) out[i+n*j]=result[j];
}
extern "C" __global__ void kmat32(const float* u, const float* w, float* out, int sx, int sy, int n, int onlyfree){
    apply2<float>(u,w,out,KF,sx,sy,n,onlyfree);
}
extern "C" __global__ void kmat64(const double* u, const double* w, double* out, int sx, int sy, int n, int onlyfree){
    apply2<double>(u,w,out,KD,sx,sy,n,onlyfree);
}
