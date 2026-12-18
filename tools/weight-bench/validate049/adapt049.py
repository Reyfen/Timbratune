"""Follow-up. Separate pitch sensitivity and score contrast from channel compensation."""
import numpy as np
from hybrid049 import read,ROOT,PATH,candidates,apply,fit
from correct049 import legacy


def adapt(values):
    base = values['adjusted']
    q = (values['pitch-0.1']-base)*10
    result = {}
    for family,b in [('sensor',values['cancel-source-6-old-0.5']),
                     ('control',values['cancel-source-6-plain-0.5']),
                     ('speaker',values['embedding-0-solo-0.5']),
                     ('distilled',values['embedding-0-plus-0.5'])]:
        for g in [.1,.2]:
            # Apply less of the pitch adjustment on strongly light/heavy estimates.
            for form,h in [('flat',q),('local',q*np.exp(-((b-4.15)/.65)**2))]:
                p = b+g*h
                for gain in [1.,1.15,1.3]:
                    z = p+(gain-1)*(p-4.2).clip(-1.5,1.5)
                    result[f'{family}-{form}-{g:g}-{gain:g}'] = z.clip(1,7)
    return result


def generate():
    data = read('dev')
    params = fit(data['x'],data['old'])
    for name in ['dev','edit','tt','libri','vctk','teacher','ears']:
        source = 'dev' if name=='edit' else name
        d = read(source)
        base = d['base']
        result = read(name+'-pred')
        if name in ['edit','teacher']:
            z = read('heldout') if name=='edit' else apply(d['x'],params)
            v = legacy(source,d)
            result.update(candidates(base,v[:,PATH] if name=='edit' else v,z))
        result.update(adapt(result))
        np.savez(ROOT/(name+'-pred.npz'),**result)
        print(name,len(result))


if __name__=='__main__':
    generate()
