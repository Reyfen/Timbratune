"""Fix candidates using the teacher data before transfer. Use a matched-gain control."""
import numpy as np
import pandas as pd
from adaptive411 import ROOT,PREV,heldout
from freeze import verify


def summarize(g):
    a,b = g['weight-native'],g['weight-virtual']
    contrast = .5*(a.mean()+b.mean())
    pitch,size = [np.mean([abs(g[k+'-'+p]).mean() for p in ['native','virtual']]) for k in ['pitch','size']]
    mic = abs(a-b).mean()
    shift = np.mean([abs(g[k]-g['control']).mean() for k in ('against','with')])
    return dict(native=(a>0).sum(),sim=(b>0).sum(),both=((a>0)&(b>0)).sum(),
                clear=((a>.10)&(b>.10)).sum(),contrast=contrast,pitch=pitch,size=size,mic=mic,shift=shift,
                **{k:(g[k]>0).sum() for k in ['against','control','with']})


def choose():
    verify()
    arrays = heldout()
    for trial,k in [('adjusted','adjusted'),('relative','tracker'),('full','full')]:
        prev = pd.read_csv(PREV/'stress.csv')
        for path in ('against','with','control'):
            expected = prev[(prev.path==path)&(prev.group=='VVD')].sort_values('pair')[trial]
            np.testing.assert_allclose(arrays[path][k],expected,atol=2.e-6)
    result = pd.DataFrame([dict(name=k,**summarize({case:q[k] for case,q in arrays.items()}))
                           for k in arrays['weight-native']]).set_index('name')
    ref = result.loc['tracker']
    result['retain'] = ((result.native>=ref.native)&(result.sim>=ref.sim)&(result.both>=ref.both)&
                        (result.clear>=ref.clear)&(result.contrast>=.8*ref.contrast))
    # Protection against trivial scaling using contrast-normalized penalties.
    for k in ['pitch','size','mic','shift']:
        result[k+'Equal'] = result[k]*ref.contrast/result.contrast.clip(.05)
    result['utility'] = (result.native+result.sim+2*result.both+result.clear+result.control
                         +result.against+result['with']-12*(result.pitchEqual+result.sizeEqual+
                         result.micEqual+result.shiftEqual))
    result.to_csv(ROOT/'teacher.csv')
    rows = result.iloc[4:]
    choices = []
    for subset in [rows[~rows.index.str.startswith('pitch')],rows[rows.index.str.startswith('pitch')]]:
        eligible = subset[subset.retain]
        pick = (eligible if len(eligible) else subset).utility.idxmax()
        choices.append(pick)
        print('Eligible',len(eligible),'of',len(subset),'reporting',pick)
    (ROOT/'winners.txt').write_text('\n'.join(choices),encoding='utf-8')
    np.savez(ROOT/'held-teachers.npz',**{k+'_'+tag:v for tag,a in arrays.items() for k,v in a.items()})
    print(result.loc[['adjusted','tracker','full','bounded',*choices]].round(3).to_string())


if __name__=='__main__':
    choose()
