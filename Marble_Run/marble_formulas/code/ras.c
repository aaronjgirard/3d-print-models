/* Copyright 2026 Aaron Girard */
/* SPDX-License-Identifier: Apache-2.0 */
#include <math.h>
/* v: n triangles x 9 screen coords (x,y,depth; larger depth = nearer); col: n x 3 */
void ras(const double *v,const float *col,int n,int W,int H,unsigned char *img,float *zb){
 for(int k=0;k<n;k++){const double*p=v+9*k;
  double x0=p[0],y0=p[1],x1=p[3],y1=p[4],x2=p[6],y2=p[7];
  double A=(x1-x0)*(y2-y0)-(x2-x0)*(y1-y0); if(fabs(A)<1e-9)continue;
  int ax=(int)floor(fmin(x0,fmin(x1,x2))),bx=(int)ceil(fmax(x0,fmax(x1,x2)));
  int ay=(int)floor(fmin(y0,fmin(y1,y2))),by=(int)ceil(fmax(y0,fmax(y1,y2)));
  if(ax<0)ax=0; if(ay<0)ay=0; if(bx>=W)bx=W-1; if(by>=H)by=H-1;
  for(int y=ay;y<=by;y++)for(int x=ax;x<=bx;x++){
   double px=x+.5,py=y+.5;
   double w0=((x1-px)*(y2-py)-(x2-px)*(y1-py))/A, w1=((x2-px)*(y0-py)-(x0-px)*(y2-py))/A, w2=1-w0-w1;
   if(w0<-1e-7||w1<-1e-7||w2<-1e-7)continue;
   float z=(float)(w0*p[2]+w1*p[5]+w2*p[8]);
   if(z>zb[y*W+x]){zb[y*W+x]=z; for(int c=0;c<3;c++)img[3*(y*W+x)+c]=(unsigned char)(col[3*k+c]*255);}
  }
 }
}
