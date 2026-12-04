"""Plot measured latency ranges and emitted text sizes without inventing data."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parents[1]
data=json.loads((root/'results/summary.json').read_text())
cases=list(dict.fromkeys(x['case'] for x in data))
variants=['stock','disabled','budget']
fig,axes=plt.subplots(1,2,figsize=(10,3.7))
for j,name in enumerate(variants):
    group=[next(r for r in data if r['case']==case and r['variant']==name) for case in cases]
    positions=[i+(j-1)*.24 for i in range(len(cases))]
    med=[r['median_s']*1000 for r in group]
    errors=[[m-r['min_s']*1000 for m,r in zip(med,group)],
            [r['max_s']*1000-m for m,r in zip(med,group)]]
    axes[0].bar(positions,med,width=.23,label=name,yerr=errors,capsize=2)
    axes[1].bar(positions,[r['text_bytes']/1024 for r in group],width=.23,label=name)
for ax in axes:
    ax.set_xticks(range(len(cases)),[c.replace('shifted_uniform','profile shift') for c in cases],rotation=12)
    ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
axes[0].set_ylabel('Batch wall time (ms)');axes[0].set_title('Median with observed min-max')
axes[1].set_ylabel('.text size (KiB)');axes[1].set_title('Emitted machine-code section')
axes[0].legend(fontsize=8);fig.tight_layout()
fig.savefig(root/'results/layout_results.png',dpi=180)
plt.close(fig)
