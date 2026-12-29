import argparse, pathlib, zipfile, math, json
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
ap=argparse.ArgumentParser();ap.add_argument('--main',type=Path,required=True);ap.add_argument('--exp09',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--replay',type=Path);a=ap.parse_args()
out=a.out;out.mkdir(parents=True,exist_ok=True)
genes=['m_range','m_fov','m_vmax','m_amax','s_separation','s_alignment','s_cohesion','s_foraging','s_avoidance','s_exploration']
labels=['Радіус','Кут поля зору','Макс. швидкість','Макс. прискорення','Розділення','Вирівнювання','Згуртованість','Ресурси','Уникнення поверхонь','Дослідження простору']
colors=dict(A='#333333',B='#006c9a',C='#c5671b',D='#227c52')
t=stats.t.ppf(.975,29)
def ci(x):
 x=np.asarray(x,dtype=float);assert len(x)==30
 mean=x.mean();half=t*x.std(ddof=1)/np.sqrt(len(x));return mean,mean-half,mean+half
episodes=pd.read_csv(a.main/'episodes_all.csv',dtype={'world_seed':str})
assert len(episodes)==24720
train=episodes[episodes.phase=='train']; 
assert len(train)==24000
tm=train.groupby(['block','mode','generation'])[['q','final_polarization','final_clusters','cumulative_isolation']].mean().reset_index()
assert len(tm)==12000
tr=[]
for (m,g),f in tm.groupby(['mode','generation']):
 for metric in ['q','final_polarization','final_clusters','cumulative_isolation']:
  mean,lo,hi=ci(f[metric]);tr.append(dict(mode=m,generation=g,metric=metric,mean=mean,lo95=lo,hi95=hi))
tr=pd.DataFrame(tr);tr.to_csv(out/'training_trajectories.csv',index=False)
fig,axs=plt.subplots(2,2,figsize=(9.0,6.5),constrained_layout=True)
for ax,metric,ylabel in zip(axs.ravel(),['q','final_polarization','final_clusters','cumulative_isolation'],['Q, ресурсів/с','Кінцева поляризація','Кількість компонент','Частка ізольованих агентокроків']):
 for m,color in colors.items():
  d=tr[(tr['mode']==m)&(tr.metric==metric)]
  ax.plot(d.generation,d['mean'],color=color,lw=1.25,label=m);ax.fill_between(d.generation,d.lo95,d.hi95,color=color,alpha=.10)
 ax.set(xlabel='Навчальне покоління',ylabel=ylabel);ax.grid(alpha=.23)
axs[0,0].legend(ncol=4,frameon=False,loc='lower right');fig.savefig(out/'training.png',dpi=250);plt.close(fig)
# Endpoints and within-population distribution from exact genotype archives
rows=[]
for p in sorted((a.main/'runs').iterdir()):
 block,mode=p.name.split('-');data=pd.read_csv(p/'genomes.csv')
 assert len(data)==10100 and data.generation.nunique()==101 and (data.groupby('generation').size()==100).all()
 for g,frame in data.groupby('generation'):
  for j,gene in enumerate(genes):
   x=frame[gene].to_numpy();assert np.isfinite(x).all() and (x>=0).all() and (x<=1).all()
   rows.append((int(block),mode,g,gene,(((mode in 'CD') if j<4 else (mode in 'BD'))),x.mean(),x.std(ddof=0),(x==0).mean(),(x==1).mean(),np.quantile(x,.1),np.quantile(x,.9)))
gene=pd.DataFrame(rows,columns=['block','mode','generation','gene','enabled','mean','within_sd','at_zero','at_one','p10','p90']);assert len(gene)==121200
gene.to_csv(out/'gene_block_trajectory.csv',index=False)
# Check block means against original audit gene_bounds file
bounds=pd.read_csv(a.main/'gene_bounds.csv');m=gene.merge(bounds,on=['block','mode','generation','gene'],suffixes=('','_orig'),validate='one_to_one')
assert len(m)==121200 and np.max(np.abs(m['mean']-m.mean_orig))<1e-12 and np.max(abs(m.at_zero*100-m.exact_zero))<1e-9 and np.max(abs(m.at_one*100-m.exact_one))<1e-9
gr=[]
for (m,g,k),d in gene.groupby(['mode','generation','gene']):
 mean,lo,hi=ci(d['mean']);gr.append(dict(mode=m,generation=g,gene=k,mean=mean,lo95=lo,hi95=hi,within_sd=d.within_sd.mean(),p10=d.p10.mean(),p90=d.p90.mean(),at_zero=d.at_zero.mean(),at_one=d.at_one.mean(),enabled=bool(d.enabled.iloc[0])))
gr=pd.DataFrame(gr);gr.to_csv(out/'gene_trajectories.csv',index=False)
end=gr[gr.generation.isin([0,100])].copy();end.to_csv(out/'gene_endpoints.csv',index=False)
for name,indices,shape in [('morphology',list(range(4)),(2,2)),('strategy',list(range(4,10)),(3,2))]:
 fig,axs=plt.subplots(*shape,figsize=(9,3.0*shape[0]),constrained_layout=True)
 for ax,j in zip(axs.ravel(),indices):
  for m,color in colors.items():
   d=gr[(gr['mode']==m)&(gr.gene==genes[j])]
   # B/C fixed curves overlap A, omit redundant fixed curve but show anchor via A
   if not (m=='A' or d.enabled.iloc[0]):continue
   ax.plot(d.generation,d['mean'],label=m,color=color,lw=1.3);ax.fill_between(d.generation,d.lo95,d.hi95,color=color,alpha=.10)
  ax.set(title=labels[j],xlabel='Покоління',ylabel='Нормоване значення',ylim=(0,1));ax.grid(alpha=.23)
 axs[0,0].legend(ncol=3,loc='best',frameon=False);fig.savefig(out/(name+'.png'),dpi=250);plt.close(fig)
h=episodes[episodes.phase.str.startswith('holdout')].copy()
metrics=['q','final_polarization','final_clusters','cumulative_isolation']
if a.replay:
 replay=pd.read_csv(a.replay,dtype={'world_seed':str});assert len(replay)==720
 keys=['block','mode','phase','generation','replicate','world_seed'];h=h.merge(replay,on=keys,suffixes=('','_r'),validate='one_to_one')
 for k in metrics:assert np.max(np.abs(h[k]-h[k+'_r']))<1e-12
 metrics+=['compactness','largest_cluster_share','mean_degree','zero_neighbor_fraction']
hr=[]
for (m,phase),d in h.groupby(['mode','phase']):
 bd=d.groupby('block')[metrics].mean()
 for k in metrics:
  mean,lo,hi=ci(bd[k]);hr.append(dict(mode=m,phase=phase,metric=k,mean=mean,lo95=lo,hi95=hi))
for m,d in h.groupby('mode'):
 pivot=d.groupby(['block','phase'])[metrics].mean().unstack('phase')
 for k in metrics:
  mean,lo,hi=ci(pivot[(k,'holdout_final')]-pivot[(k,'holdout_initial')]);hr.append(dict(mode=m,phase='change',metric=k,mean=mean,lo95=lo,hi95=hi))
pd.DataFrame(hr).to_csv(out/'holdout_collective.csv',index=False)
with zipfile.ZipFile(a.exp09) as z:
 e=pd.read_csv(z.open('results/episodes_all.csv'),dtype={'world_seed':str})
assert len(e)==540 and set(e.arm)==set(range(6));assert not e.duplicated(['block','world_seed','arm']).any()
metrics=['q','polarization','compactness','clusters','largest_cluster_share','isolation','energy_spent','contact_rate','near_rate']
res=[]
for env in range(3):
 d=e[e.arm.isin([2*env,2*env+1])]
 for k in metrics:
  p=d.pivot(index=['block','world_seed'],columns='arm',values=k);assert len(p)==90 and p.notna().all().all()
  delta=(p[2*env+1]-p[2*env]).groupby('block').mean()
  mean,lo,hi=ci(delta)
  res.append(dict(environment=['uniform500','uniform700','clustered500'][env],metric=k,intact=p[2*env].mean(),off=p[2*env+1].mean(),difference=mean,lo95=lo,hi95=hi))
pd.DataFrame(res).to_csv(out/'exp09_collective.csv',index=False)
print('Validated 121,200 gene-block-generation rows against audit and 540 matched EXP09 episodes.')
