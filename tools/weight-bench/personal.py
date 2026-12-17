"""Can a neutral pitch sweep reduce drift without using the target vowel?"""
import numpy as np
import pandas as pd
from trials import apply, modes, pairs, pitch, solve, MID, split, table
from acoustic import inventory


def centered(v, feature):
    # Fit only neutral references, from other vowel identities on this singer/mic.
    # Within-vowel centering keeps unbalanced pitch ranges from acting as vowels.
    data = v.copy()
    data["x"] = np.log2(data.note/220)
    data["reference"] = data[feature]
    data["individual"] = np.nan
    data["pooled"] = np.nan
    data["slope"] = np.nan
    for target in data.vowel.unique():
        refs = data[(data.vowel!=target)&(data.tier==0)]
        keys = ["speaker_uid","device","vowel"]
        ref = refs.groupby(keys+["note"])[["x",feature]].mean().reset_index()
        zero = ref[["x",feature]] - ref.groupby(keys)[["x",feature]].transform("mean")
        ref["xx"] = zero.x**2
        ref["xy"] = zero.x*zero[feature]
        sums = ref.groupby(keys[:2])[["xx","xy"]].sum()
        # One slope per person/device. A small ridge shrinks sparse calibration.
        for (speaker,dev), row in sums.iterrows():
            test = (data.vowel==target)&(data.speaker_uid==speaker)&(data.device==dev)
            rest = sums[sums.index.get_level_values(0)!=speaker].sum()
            data.loc[test,"slope"] = row.xy/(row.xx+2)
            for name,b in [("individual",row.xy/(row.xx+2)), ("pooled",rest.xy/rest.xx)]:
                data.loc[test,name] = data.loc[test,feature]-b*data.loc[test,"x"]
    return data


def run():
    v = modes(inventory())
    w = split(table("shifted"),1,48)
    unseen = []
    for singer in range(1,5):
        b = pd.Series(solve(v[v.singer!=singer],w,MID,15,3,10),index=MID)
        unseen.append(apply(v[v.singer==singer], {"joint":b/b.clip(lower=0).sum()}))
    d = pd.concat(unseen)
    cols = ["reference","pooled","individual"]
    for feature in ["joint","alpha","original"]:
        scored = centered(d,feature)
        print(feature, "median fitted slopes by singer", scored.groupby("singer").slope.median().round(2).to_numpy())
        same = pairs(scored,cols)
        assert np.allclose(same.reference, same.individual)
        print("same note",len(same),(same.reference>0).mean().round(3))
        print("columns",cols)
        for tier in [0,1,2]:
            diff = pitch(scored[scored.tier==tier],cols)
            print("tier",tier, "octave drift",len(diff),diff.abs().median().round(2).to_numpy(),
                  "90%",diff.abs().quantile(.9).round(2).to_numpy())
        keys = ["speaker_uid","device","vowel"]
        group = scored.groupby(keys+["tier","note"])[cols].mean().reset_index()
        x = group[group.tier==0].merge(group[group.tier==2],on=keys, suffixes=("_n","_f"))
        st = 12*np.log2(x.note_f/x.note_n)
        for mask in [st.between(5.9,12.1),st.between(-12.1,-5.9)]:
            s = x[mask]
            result = s[[c+"_n" for c in cols]].to_numpy()>s[[c+"_f" for c in cols]].to_numpy()
            print("full minus neutral semitones", round(st[mask].median(),1),len(s),
                  "fraction ordered",result.mean(axis=0).round(3))


if __name__=="__main__":
    run()
