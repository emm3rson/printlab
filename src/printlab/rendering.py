"""Orthographic triangle render from actual geometry, including depth occlusion."""
import numpy as np
from PIL import Image
from .geometry import mesh

def render(data,path,view='perspective',size=800):
    directions={'top':[0,0,1],'underside':[0,0,-1],'front':[0,-1,0],'right':[1,0,0],'perspective':[1,-1,1]}
    direction=np.array(directions[view],float);direction/=np.linalg.norm(direction)
    up=np.array([0,1,0] if view=='top' else [0,-1,0] if view=='underside' else [0,0,1],float)
    right=np.cross(up,direction);right/=np.linalg.norm(right);up=np.cross(direction,right)
    light_direction=direction+right*.35+up*.55
    light_direction/=np.linalg.norm(light_direction)
    basis=np.stack([right,up,direction],axis=1)
    parts=[(mesh(p),float(p.get('shade',.7))) for p in data['parts']]
    allv=np.vstack([m.vertices@basis for m,_ in parts]);lo=allv.min(0);hi=allv.max(0)
    center=(lo+hi)/2;scale=(size*.88)/max(hi[0]-lo[0],hi[1]-lo[1],1e-9)
    pixels=np.full((size,size,3),242,dtype=np.uint8);depth=np.full((size,size),-np.inf)
    for m,shade in parts:
        vertices=(m.vertices@basis-center)*scale
        vertices[:,0]+=size/2;vertices[:,1]=size/2-vertices[:,1]
        for tri,normal in zip(vertices[m.faces],m.face_normals):
            x0,y0=np.maximum(np.floor(tri[:,:2].min(0)).astype(int),0);x1,y1=np.minimum(np.ceil(tri[:,:2].max(0)).astype(int),size-1)
            if x1<x0 or y1<y0:continue
            a,b,c=tri;den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
            if abs(den)<1e-12:continue
            yy,xx=np.mgrid[y0:y1+1,x0:x1+1];xx=xx+.5;yy=yy+.5
            w0=((b[1]-c[1])*(xx-c[0])+(c[0]-b[0])*(yy-c[1]))/den
            w1=((c[1]-a[1])*(xx-c[0])+(a[0]-c[0])*(yy-c[1]))/den;w2=1-w0-w1
            z=w0*a[2]+w1*b[2]+w2*c[2];region=depth[y0:y1+1,x0:x1+1]
            mask=(w0>=-1e-8)&(w1>=-1e-8)&(w2>=-1e-8)&(z>region+1e-8)
            light=.7+.3*abs(float(np.dot(normal,light_direction)))
            value=round(np.clip(shade*light,0,1)*255)
            region[mask]=z[mask];pixels[y0:y1+1,x0:x1+1][mask]=value
    Image.fromarray(pixels).save(path)
