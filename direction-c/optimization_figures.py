"""Render slide figures from the checked internal validation tables."""
from evaluate import HERE, B, read
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

out=HERE/'results/optimization'
font_manager.fontManager.addfont('C:/Windows/Fonts/msyh.ttc')
plt.rcParams.update({'font.family':'Microsoft YaHei','font.size':12,'axes.spines.top':False,
                     'axes.spines.right':False,'axes.unicode_minus':False,'text.color':'#17344b'})
colors=['#516981','#be551a','#007a71']
groups=[('dinov2-small','full'),('dinov2-small','cross'),('resnet50-v2','full'),('resnet50-v2','cross')]
labels=['DINOv2 · 完整库','DINOv2 · 跨视角','ResNet50 · 完整库','ResNet50 · 跨视角']
def subset(data,i,**where):
    return [r for r in data if (r['model'],r['condition'])==groups[i] and all(r[k]==v for k,v in where.items())]
def panel(title,note):
    fig,axes=plt.subplots(2,2,figsize=(14,9))
    fig.subplots_adjust(left=.085,right=.96,top=.80,bottom=.11,hspace=.50,wspace=.23)
    fig.text(.06,.923,title,fontsize=23,weight='bold')
    fig.text(.06,.868,note,fontsize=12)
    for ax,label in zip(axes.flat,labels):
        ax.set_title(label,loc='left',fontsize=14)
        ax.grid(alpha=.18)
        ax.set_axisbelow(True)
    return fig,axes.flat
def finish(fig,name,foot):
    fig.text(.06,.025,foot,fontsize=11)
    fig.savefig(out/(name+'.png'),dpi=155)
    plt.close(fig)

pred=read(B/'optimization/results/predictions.csv')
screen=read(out/'screening.csv')
fig,axes=panel('低分差优先复核，能覆盖多少首位错误？','横轴按地点分差从小到大纳入查询。曲线表示已捕获的基线错误比例，圆点为五折阈值策略的实际结果。')
for i,ax in enumerate(axes):
    data=sorted(subset(pred,i),key=lambda r:(float(r['gap']),r['query_id']))
    bad=np.array([r['truth']!=r['E0'] for r in data])
    ax.set(xlim=(0,100),ylim=(0,105),xlabel='复核比例 (%)',ylabel='错误覆盖率 (%)')
    if bad.sum()==0:
        ax.text(.5,.5,'基线 120 / 120 命中，错误覆盖率不适用',ha='center',transform=ax.transAxes)
        continue
    ax.plot([0,100],[0,100],'--',color='#b8bdc0')
    ax.step(np.arange(121)/1.2,np.r_[0,bad.cumsum()]*100/bad.sum(),where='post',lw=2,color=colors[2])
    r=subset(screen,i,split='all')[0]
    x,y=float(r['trigger_pct']),float(r['error_coverage_pct'])
    ax.scatter(x,y,color=colors[1],s=70,zorder=3)
    ax.text(.96,.12,f"E6 覆盖 {r['flagged_errors']} / {r['errors']} 个错误",ha='right',transform=ax.transAxes)
finish(fig,'coverage','灰色虚线为等概率随机抽取的期望。各折阈值不同，E6 圆点不必落在全局分差排序曲线上。')

risk=read(out/'risk.csv')
modes=['E0','E4','E6']
fig,axes=panel('覆盖率提高时，已定位查询的错误率如何变化？','按原始分差由大到小接受查询。风险 = 已接受查询中的错误数 / 已接受查询数。每组 120 张。')
ymax=max(20,max(float(r['risk_pct']) for r in risk)*1.08)
for i,ax in enumerate(axes):
    for mode,col,style in zip(modes,colors,['-',':','--']):
        rows=subset(risk,i,mode=mode)
        ax.plot([float(r['coverage_pct']) for r in rows],[float(r['risk_pct']) for r in rows],style,color=col,lw=2)
    ax.set(xlim=(0,100),ylim=(-.8,ymax),xlabel='接受查询比例 (%)',ylabel='风险 (%)')
fig.legend(['E0 原始','E4 全量重排','E6 按需重排'],loc='upper right',ncol=3,frameon=False,bbox_to_anchor=(.97,.978))
finish(fig,'risk','暂缓查询不计作正确。曲线重合表示对应风险相同。所有结果均为校园内部验证。')

timing=read(out/'timing.csv')
fig,axes=panel('同机查询延迟与首位命中率','柱长为端到端平均耗时，右侧列出实测首位命中率和局部验证调用率。每个条件 3 轮，每轮 120 张。')
limit=max(float(r['mean_ms']) for r in timing)*1.96
for i,ax in enumerate(axes):
    for j,(mode,col) in enumerate(zip(modes,colors)):
        r=subset(timing,i,mode=mode,trial='all')[0]
        v=float(r['mean_ms'])
        ax.barh(j,v,color=col,height=.54)
        ax.text(v+limit*.015,j,f"{v:.1f} ms   命中 {float(r['online_accuracy_pct']):.1f}%   调用 {int(r['calls'])/3.6:.1f}%",va='center',fontsize=10)
    ax.set(yticks=range(3),yticklabels=modes,xlim=(0,limit),xlabel='平均耗时 (ms)')
    ax.invert_yaxis()
finish(fig,'latency','E0 原始检索   /   E4 全量几何重排   /   E6 按需几何重排。单图 CPU 四线程，排除建库与模型加载。')

ab=read(out/'ablation.csv')
fig,ax=plt.subplots(figsize=(14,7.875))
ax.axis('off')
fig.text(.07,.89,'七种策略的首位命中数',fontsize=24,weight='bold')
fig.text(.07,.82,'每列 120 张相同查询。完整库 60 张，跨视角库排除同方向后保留 40 张。',fontsize=14)
cells=[]
for j,name in enumerate(['原始检索','等权投票','加权投票','匹配数重排','全量几何重排','随机等量复核','按需几何重排']):
    row=[f'E{j}   {name}']
    for i in range(4):
        r=subset(ab,i,mode=f'E{j}',split='all')[0]
        row.append(f"{float(r['hits']):.2f} ± {float(r['hit_sd']):.2f}" if j==5 else str(int(float(r['hits']))))
    cells.append(row)
t=ax.table(cellText=cells,colLabels=['方法',*labels],cellLoc='center',bbox=[-.07,.065,1.14,.81])
t.auto_set_font_size(False)
t.set_fontsize(13)
for (i,j),cell in t.get_celld().items():
    cell.set_edgecolor('white')
    cell.set_facecolor('#15364b' if not i else '#d5eee9' if i==7 else '#e9eff3' if i%2 else '#f5f7fa')
    cell.set_text_props(color='white' if not i else '#143c4b')
finish(fig,'ablation','E5 显示 30 个随机种子的均值 ± 总体标准差。E3、E4、E6 使用 B 的内部验证表，投票由 C 按规则复算。')
