"""Regression checks for the aggregate results. No audio, network or private files required."""
from pathlib import Path
import numpy as np
import pandas as pd

HERE=Path(__file__).parent
BANDS=[f"band{i}" for i in range(5)]


def read(name):
    return pd.read_csv(HERE/(name+".csv"))


def close(a,b,atol=.0001):
    np.testing.assert_allclose(a,b,atol=atol,rtol=0)


def checks():
    group=read("confidence-groups")
    summary=read("confidence-summary").query("subset=='all'")
    assert len(summary)==12
    for s in summary.itertuples():
        bins=group[(group.method==s.method)&(group.condition==s.condition)]
        assert len(bins)==5 and bins["count"].sum()==s.count==480
        n={"other":21,"mic_only":3}.get(s.condition,7)
        assert s.usable_repeats==s.count*n
        close((bins.average*bins["count"]).sum()/s.count,s.average)
        close(s.average+s.reversal_rate,100)
    repeat=read("hybrid-repeatability")
    assert len(repeat)==6 and (repeat[BANDS].sum(axis=1)==480).all()
    for level in ["clean","medium"]:
        report=read("hybrid-"+level).set_index("method")
        freq=read("hybrid-distribution-"+level).set_index("method")
        assert (freq[BANDS].sum(axis=1)==132).all()
        close(freq.mean_pair,report.loc[freq.index].accuracy)
        close(100*(1-report.loss/report.loc["no_change","mae"]),report.weighted,.0002)
        close(report.loc["release","mae"]-report.mae,report.mae_gain)
        assert (report.rmse>=report.mae).all()
        assert (report.outside_half<=report.mae).all()
        r=report.loc[["release","hybrid"]]
        expected=[178,201] if level=="clean" else [160,189]
        close(r.accuracy*324/100,expected)
        close(r.big*76/100,[41,53] if level=="clean" else [42,54])
        assert (r.low<=r.accuracy).all() and (r.accuracy<=r.high).all()
        control=read("song-control").query("level==@level and subset=='all'").set_index("method")
        close(control.loc[r.index].pct,r.accuracy)
        blend=read("blend-test").query("level==@level").set_index("old_share")
        close(blend.loc[[1.,0.]].accuracy,r.accuracy)
        close(blend.loc[[1.,0.]].mae,r.mae)
        for k in ["fixed","other","medium","mic_only"]:
            close(blend.loc[0,"repeat_"+k],repeat.set_index("case").loc[k,"average"])
        section=read("short-test").query("level==@level and scope=='all' and how=='single'").set_index("method")
        close(blend.loc[[1.,0.]].short_pct,section.loc[r.index].pct)
        close(blend.loc[[1.,0.]].short_mae,section.loc[r.index].mae)
        bands=read("short-confidence").query("level==@level").copy()
        bands=bands[bands.subset.isin(group.band)]
        assert (bands.groupby("method").sections.sum()==2230).all()
        close(bands.groupby("method").correct.sum().loc[r.index],section.loc[r.index].correct)
        speech=read("speech-test").query("level==@level and subset=='all'")
        assert (speech.n==8385).all() and (speech.rankable==7670).all()
        close(speech.pct,100*speech.correct/speech.rankable)
    print("Verified paired counts, distributions, error scales, controls, short sections and blend endpoints.")


if __name__=="__main__":
    checks()
