"""Learn a second estimate of spectral shift under large pitch and tract changes."""
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from vowels import PROJ


def train_guard(raw,linear):
    # Explain variation other than the applied shelf, preserving each speaker's
    # average offset. This fit cannot use intended pitch, size or words.
    train=[key for key in raw if int(key.split('_')[0])<=48]
    z=np.vstack([raw[k] for k in train])
    people=np.concatenate([np.repeat(int(k.split('_')[0]),len(raw[k])) for k in train])
    tilt=np.concatenate([np.repeat(float(k.split('_')[-1]),len(raw[k])) for k in train])
    residue=z[:,1:14]@linear-tilt
    for i in np.unique(people):
        residue[people==i]-=residue[people==i].mean()
    reg=ExtraTreesRegressor(n_estimators=60,min_samples_leaf=24,max_features=.8,
                            random_state=583,n_jobs=4).fit(features(z),residue)
    reg.n_jobs=1
    return reg


def features(z):
    return np.column_stack([z[:,1:14]@PROJ,z[:,-2:]])


def apply_guard(raw,linear,reg):
    mat=np.vstack(list(raw.values()))
    corrected=mat[:,1:14]@linear-reg.predict(features(mat))
    return dict(zip(raw,np.split(corrected,np.cumsum([len(x) for x in raw.values()])[:-1])))
