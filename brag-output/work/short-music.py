import numpy as np, wave
sr=48000
mix=np.zeros((sr*12,2))
rng=np.random.default_rng(32)
def sound(start,d,n,amp,pan=0,kind='key'):
    a=int(start*sr)
    t=np.arange(min(int(d*sr),len(mix)-a))/sr
    phase=2*np.pi*440*2**((n-69)/12)*t
    x=np.sin(phase)+.23*np.sin(phase*2.003)+.07*np.sin(phase*3)
    if kind=='kick': x=np.sin(2*np.pi*(49*t+2.8*(1-np.exp(-38*t))))
    if kind=='hat': x=np.diff(rng.normal(size=len(t)+1))*.3
    if kind=='pad': x=np.sin(phase)+.55*np.sin(phase*1.004)
    env=(1-np.exp(-t/(.065 if kind=='pad' else .003)))*np.exp(-t/d*(2 if kind=='pad' else 5))*np.minimum(1,(d-t)*15)
    mix[a:a+len(t)]+=amp*(x*env)[:,None]*np.array([1-pan,1+pan])
for i in range(6):
    bass,*chord=[[38,57,61,64,66],[42,57,61,64,69],[33,56,59,61,64],[40,56,59,62,66]][i%4]
    if i==5: bass,*chord=[33,57,61,64,71]
    for j,n in enumerate(chord):sound(2*i+j*.022,2.5,n,.053,(j-1.5)*.28,'pad')
    sound(i*2,1.85,bass,.21)
    for j in range(8 if i<5 else 2):
        t=2*i+j*.25
        if j in [0,4,7] and i!=8:sound(t,.45,0,.28,0,'kick')
        if j%2:sound(t,.13,0,.08,-.25,'hat')
        if j in [2,6]:sound(t,.24,0,.16,.15,'hat')
        if j in ([0,3,5] if i%2==0 else [1,4,6]):
            n=chord[(i+j)%4]+12
            sound(t,.95,n,.105,.24)
            sound(t+.375,.8,n,.035,-.55)
for t in [1.5,3,4.5,6.5,8.5,10]:
    sound(t,.75,81,.09)
    sound(t+.125,.8,88,.055)
mix[-sr:]*=np.linspace(1,0,sr)[:,None]
with wave.open('brag-output/work/short.wav','wb') as w:
    w.setparams((2,2,sr,0,'NONE',''))
    w.writeframes((np.tanh(mix*1.35)*30000).astype('<i2').tobytes())
