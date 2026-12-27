"""Track a continuous sung pitch when a stereo stem contains several simultaneous notes."""
import numpy as np
from scipy.ndimage import maximum_filter1d, median_filter


def jumps(f):
    both=(f[1:]>0)&(f[:-1]>0)
    return np.flatnonzero(both & (abs(np.diff(12*np.log2(np.maximum(f,1))))>4))+1


def suspect(f):
    edges=jumps(f)
    return len(edges)>=3 and np.any(edges[2:]-edges[:-2]<45)


def stabilize(mid,left,right):
    # Leave solo lines alone. Require both repeated abrupt leaps and stereo disagreement.
    if not suspect(mid):
        return mid.copy()
    pulse=np.zeros(len(mid))
    pulse[jumps(mid)]=1
    conflict=(left>0)&(right>0)&(abs(np.log2(np.maximum(left,1)/np.maximum(right,1)))>.12)
    unstable=(np.convolve(pulse,np.ones(45),'same')>=3)&(maximum_filter1d(conflict,21))
    if not unstable.any():
        return mid.copy()
    result=mid.copy()
    regions=maximum_filter1d(unstable,61)
    edges=np.flatnonzero(np.diff(np.r_[False,regions,False])).reshape(-1,2)
    for start,stop in edges:
        candidates=np.column_stack([mid,left,right])[start:stop].copy()
        # Preserve actual breaths. Permit channel evidence through a brief mid dropout.
        valid=(candidates[:,0]>0)|((candidates[:,1]>0)&(candidates[:,2]>0))
        for a,b in np.flatnonzero(np.diff(np.r_[False,valid,False])).reshape(-1,2):
            if b-a<5:
                continue
            hz=candidates[a:b]
            notes=12*np.log2(np.maximum(hz,1))
            agreement=(abs(notes[:,:,None]-notes[:,None,:])<.7).sum(2)
            cost=np.where(hz>0,.09*(3-agreement)+[0,.09,.09],1e6)
            step=abs(notes[1:,None,:]-notes[:-1,:,None])
            penalty=np.minimum(14,np.maximum(0,step-.55)*1.25)
            back=np.zeros(cost.shape,dtype=int)
            for i in range(1,len(notes)):
                paths=cost[i-1,:,None]+penalty[i-1]
                back[i]=paths.argmin(0)
                cost[i]+=paths.min(0)
            idx=int(cost[-1].argmin())
            path=np.empty(len(notes))
            for i in reversed(range(len(notes))):
                path[i]=hz[i,idx]
                idx=back[i,idx]
            result[start+a:start+b]=median_filter(path,size=5,mode='nearest')
    return result
