"""Short natural reference for each local take. Use only on other performances."""
import numpy as np
from frames49 import tt,extract,DIR,save,RATE
from time49 import pack


def run():
    data = []
    support = []
    for i in range(8):
        x = extract([u[13*RATE:16*RATE] for u in tt(i)],DIR/'scratch')
        data.append(pack(x))
        support.append(x['support'])
        print(i,x['support'])
    save(DIR/'short.npz',x=np.stack(data),support=np.stack(support))


if __name__=='__main__':
    run()
