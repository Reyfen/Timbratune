"""Independent thick-thin ratings, pitch controls, speaker-held-out prediction."""
from pathlib import Path
import numpy as np
import pandas as pd
import soundfile as sf
from scipy.stats import rankdata

from acoustic import OUT, resample, BANDS
from external import probe
from trials import apply, table, MID
from validate import selected

COLS = ["legacy", "v040", "original", "alpha", "joint"]


def listeners():
    r = pd.read_csv(OUT/"vi.tsv", sep="\t")
    r["rec_id"] = r.wav_path.map(lambda p: Path(p).stem)
    assert len(r) == r.rec_id.nunique() == r.rec_id.str.split("_").str[0].nunique() == 130
    def clips():
        for key in r.rec_id:
            x, fs = sf.read(OUT/"libri"/(key+".wav"))
            yield dict(rec_id=key), resample(x, fs, 44100)
    probe("manual_extra", clips())
    probe("manual_040", clips(), "040")
    for col in ["thick-thin", "low-high", "dark-bright", "powerful-weak", "firm-relaxed"]:
        votes = r[col].str.split("-", expand=True).astype(float)
        assert votes.shape[1] == 4
        if col == "thick-thin":
            print("Thick-thin: individual vs mean of other 3, rank correlations",
                  [round(votes[i].corr(votes.drop(columns=i).mean(axis=1), method="spearman"), 2)
                   for i in votes])
        r[col] = votes.mean(axis=1)
    other = table("manual_040")[["rec_id", "legacy"]].rename(columns={"legacy":"v040"})
    return r.merge(table("manual_extra"), on="rec_id").merge(other,on="rec_id")


def residual(x, controls):
    return x-controls@np.linalg.lstsq(controls, x, rcond=None)[0]


def partial(x, y, z):
    # Partial Spearman, re-rank inside each bootstrap draw.
    u = rankdata(np.column_stack([x,y,z]),axis=0)
    a, b = residual(u[:, :2], np.column_stack([np.ones(len(u)),u[:, 2:]])).T
    return (a@b)/np.sqrt((a@a)*(b@b))


def report_ratings(d):
    y = d["thick-thin"].to_numpy()
    print("Human scale correlation with thinness (high means thinner)")
    names = ["app_hz","low-high","dark-bright","powerful-weak","firm-relaxed"]+COLS
    print(d[names].corrwith(d["thick-thin"], method="spearman").round(3))
    rng = np.random.default_rng(42)
    idx = rng.integers(len(d),size=(1200,len(d)))
    for c in COLS:
        x = d[c].to_numpy()
        for controls in [["app_hz"], ["app_hz","low-high","dark-bright"]]:
            z = d[controls].to_numpy()
            draws = [partial(x[i],y[i],z[i]) for i in idx]
            print(c, "+".join(controls), round(partial(x,y,z),3),
                  np.round(np.percentile(draws,[2.5,97.5]),3))
    # Restrict pitch comparisons with both a measured and a listener criterion.
    i, j = np.triu_indices(len(y),1)
    f = d.app_hz.to_numpy()
    h = d["low-high"].to_numpy()
    ok = (abs(12*np.log2(f[i]/f[j]))<=1) & (abs(y[i]-y[j])>=1) & (abs(h[i]-h[j])<=.75)
    i, j = i[ok], j[ok]
    X = d[COLS].to_numpy()
    print("Matched pitch pairs, unique speakers, fraction higher score = thinner",
          len(i), len(np.unique(np.r_[i,j])), (((X[i]-X[j])*(y[i]-y[j])[:,None])>0).mean(axis=0).round(3))


def prediction(d):
    # Test whether adding spectral features helps a pitch-only model predict
    # thickness in speakers it has never encountered. No listener covariates.
    y = d["thick-thin"].to_numpy()
    folds = np.array_split(np.random.default_rng(875).permutation(len(d)), 5)
    pitch = np.log2(d.app_hz.to_numpy())[:,None]
    formants = ["app_f1","app_f2","app_f3"]
    voice = ["raw","strength","pitch_span","contrast_span","legacy","joint"]
    for cols in [[], ["legacy"], ["v040"], ["joint"], MID, BANDS, formants, voice, formants+voice]:
        preds = np.empty_like(y)
        for test in folds:
            train = np.setdiff1d(np.arange(len(y)),test)
            x = np.column_stack([pitch,d[cols]])
            x = (x-x[train].mean(axis=0))/x[train].std(axis=0)
            a = x[train]
            reg = np.eye(a.shape[1])*25
            reg[0,0] = 0
            beta = np.linalg.solve(a.T@a + reg, a.T@(y[train]-y[train].mean()))
            preds[test] = y[train].mean()+x[test]@beta
        print("CV pitch +", (cols if len(cols)<2 else len(cols)), "RMSE, MAE",
              np.round([np.sqrt(((preds-y)**2).mean()),abs(preds-y).mean()],3))


if __name__ == "__main__":
    d = apply(listeners(),selected())
    print("Available counts", d[COLS+["app_hz"]].count().to_dict())
    common = d.dropna(subset=COLS+["app_hz"])
    print("Matched pair order", COLS)
    print("Common subset",len(common))
    report_ratings(common)
    prediction(common)
