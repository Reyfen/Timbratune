"""Exercise the actual .NET -> pipe -> Python path against unmodified offline 0.4.9."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import worker
from worker import BENCH,np,verify
import soundfile as sf
from channels import resample
from frames49 import extract
from time49 import pack,predict
from replay49 import evaluate
from pulse49 import features


def main():
    verify()
    dll=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else HERE/'bin/Release/net10.0/TimbraTune-Weight-0.4.9.dll'
    data=BENCH.parents[1]/'tests/Reyfen.Timbratune.Core.Tests/Fixtures'
    xs=[resample(*sf.read(f),44100) for f in sorted(data.glob('vctk_*.wav'))]
    assert len(xs)==4
    demo=np.concatenate([xs[0],np.zeros(88200),xs[2],xs[1],xs[3]])[:44100*38]
    waves=[]
    for i in range(13):
        start=int((.45 + .16*(i//4))*44100)
        waves.append(xs[i%4][start:start+88200])
    waves.extend(xs+[demo])
    # Feed the exact float input available from SoundFlow.
    waves=[v.astype('f').astype('<f8') for v in waves]
    with tempfile.TemporaryDirectory(dir=BENCH/'obj') as tmp:
        tmp=Path(tmp)
        for i,v in enumerate(waves):
            v.tofile(tmp/f'v{i}.pcm')
        np.zeros(88200,dtype='<f8').tofile(tmp/'silence.pcm')
        result=subprocess.run(['dotnet',str(dll),'--bench',str(tmp)],check=True,text=True,
                              capture_output=True,timeout=140)
        def reading(line):
            path,raw=line.split(' ',1)
            return path,json.loads(raw)['Score']
        actual=dict(map(reading,result.stdout.splitlines()[1:]))
        assert actual['silence.pcm'] is None
        values=extract(waves,tmp,whole=True)
        x=pack(values)
        phase=np.stack([features(resample(v,44100)) for v in waves])
        ref=evaluate(predict(x),phase,x[:,0],np.array([len(w)/44100 for w in waves]))[:,-1]
        hot=np.array([actual[f'v{i}.pcm'] for i in range(len(waves))])
        np.testing.assert_allclose(hot,ref,rtol=0,atol=.00001)
        print(f'{len(waves)} live and full scores. Maximum discrepancy {abs(hot-ref).max():.9f}. Silence has no score.')
    # Check all branches of the in-memory checkpoint cache, including less frequent channel routes.
    heads=worker.CachedHeads()
    rng=np.random.default_rng(49)
    probes=np.concatenate([x,rng.normal(size=(20,530))])
    # Place the routing coordinates near each class direction.
    routes=set()
    for arm,w in enumerate(heads.w):
        a=probes[-arm-1]
        a[:410]=heads.mu+heads.sd*w*50
    for v in probes:
        routes.add(int((((v[:410]-heads.mu)/heads.sd)@heads.w.T+heads.b).argmax()))
        np.testing.assert_allclose(heads.predict(v[None]),predict(v[None]),rtol=0,atol=.000001)
    assert len(routes)==4,routes
    print('All four channel routes verified.')


if __name__=='__main__':
    main()
