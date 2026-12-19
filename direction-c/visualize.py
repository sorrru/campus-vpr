from evaluate import HERE, GROUPS, CAMPUS, read
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

rows = read(HERE/"results/summary.csv")
labels = ["Campus / day","Campus / dusk","SPEDTEST","Gardens / view","Gardens / night","Gardens / both"]
keys = [(CAMPUS,"query_day"),(CAMPUS,"query_dusk")]+[(g,"query") for g in list(GROUPS)[1:]]
fig,axes = plt.subplots(1,3,figsize=(12,4.8),sharey=True)
models = sorted({r["model"] for r in rows})
for ax,k in zip(axes,[1,5,10]):
    for j,model in enumerate(models):
        values = {(r["dataset"],r["split"]):100*float(r[f"R@{k}"]) for r in rows if r["model"]==model}
        y = np.arange(len(keys))+(j-(len(models)-1)/2)*.36
        for i,key in enumerate(keys):
            if key in values:
                v = values[key]
                ax.barh(y[i],v,.32,color=["#126878","#ce6129"][j],label=model if i==0 else None)
                ax.text(v+2,y[i],f"{v:.1f}",va="center",fontsize=9)
    ax.set(xlim=(0,123),xticks=[0,50,100],yticks=range(6),yticklabels=labels,title=f"Recall@{k} (%)")
    ax.spines[:].set_visible(False)
    ax.grid(axis="x",alpha=.2)
    ax.set_axisbelow(True)
axes[0].invert_yaxis()
axes[0].legend(loc="upper left",bbox_to_anchor=(0,1.27),ncol=2,frameon=False)
fig.text(.02,.015,"Gardens Point: strict matching, 200 queries per group. Missing bars indicate unavailable runs.",fontsize=9)
fig.tight_layout(rect=(0,.055,1,1))
fig.savefig(HERE/"results/recall.png",dpi=180)
