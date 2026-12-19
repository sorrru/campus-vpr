"""Render slide-ready comparison panels and a browsable local error index."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import json, os
from PIL import Image, ImageOps, ImageDraw, ImageFont
from evaluate import ROOT, B, HERE, CAMPUS, GROUPS, manifest, read, save

OUT=HERE/'results/cases'
OUT.mkdir(exist_ok=True,parents=True)
places={r['place_id']:r['place_name'] for r in read(ROOT/'direction-a/places.csv')}
labels={CAMPUS:'校园 20 点','sped-test':'SPEDTEST','gardens-point/view':'仅视角变化',
        'gardens-point/night':'仅昼夜变化','gardens-point/both':'视角与昼夜变化'}
cases={}
for group in GROUPS:
    refs,qs=manifest(group)
    campus=group==CAMPUS
    gt={q:q.replace('_B_','_A_').replace('_C_','_A_') for q in qs} if campus else {
        r['query_id']:r['positive_reference_id'] for r in read(B/group/'ground_truth.csv')}
    for q,row in qs.items():
        assert refs[gt[q]]['place_id']==row['place_id']
        cases[group,q]=dict(group=group,label=labels[group],q=q,gt=gt[q],paths=[row['path'],refs[gt[q]]['path']],ids=[q,gt[q]],ranks=[])
    for model,base in [('dinov2',B),('resnet50',HERE/'results/resnet50')]:
        ranks=defaultdict(list)
        for r in read(base/group/'candidates.csv'):
            ranks[r['query_id']].append((int(r['rank']),r['reference_id']))
        checked={r['query_id']:r['first_hit_rank_at_10'] for r in read(HERE/'results'/model/group/'per_query.csv')}
        for q,row in qs.items():
            c=cases[group,q]
            items=sorted(ranks[q])
            assert [k for k,_ in items]==list(range(1,11))
            hit=next((k for k,r in items if (refs[r]['place_id']==row['place_id'] if campus else r==gt[q])),None)
            assert str(hit or '')==checked[q]
            top=items[0][1]
            c['paths'].append(refs[top]['path'])
            c['ids'].append(top)
            c['ranks'].append(hit)

def caption(s):
    if s.startswith('P'):
        p,t,v=s.split('_')
        return p+' '+places[p]+' · '+dict(front='正面',left='左侧',right='右侧')[v]
    if s.startswith('gp_'):
        _,t,v,i=s.split('_')
        return ('白天' if t=='day' else '夜间')+('左侧' if v=='left' else '右侧')+' · '+i
    return s.split('_')[1]

def rank(k):
    return '首位命中' if k==1 else (f'第 {k} 名命中' if k else '前十未命中')

errors=[]
for c in cases.values():
    if c['ranks']==[1,1]:continue
    assert all((ROOT/p).is_file() for p in c['paths'])
    c['names']=[caption(i) for i in c['ids']]
    errors.append(c)
save(OUT/'errors.csv','dataset,query_id,example_reference,dino_top1,resnet_top1,dino_first_hit_at_10,resnet_first_hit_at_10',
     [[c['group'],*c['ids'],*c['ranks']] for c in errors])
print(len(errors),'error cases')

pages=[
('campus','校园定位','数学馆出现在 10 次误判中的 6 次',
 'ResNet50 的 10 次首位误判均在前五名内命中。下图选取白天和傍晚各一例。',
 [(CAMPUS,'P17_B_left','白天'),(CAMPUS,'P16_C_left','傍晚')]),
('sped','SPEDTEST','同一测试集上，两个模型各有独自命中的场景',
 '607 次查询中，仅 DINOv2 首位命中 103 次，仅 ResNet50 首位命中 41 次。',
 [('sped-test','sped_0000021_query','案例 A'),('sped-test','sped_0000017_query','案例 B')]),
('gardens','GARDENS POINT','单独改变视角或光照，首位命中的模型不同',
 '仅视角变化时，ResNet50 首位命中 54 次，DINOv2 为 38 次。仅昼夜变化时，两者分别命中 34 次和 52 次。',
 [('gardens-point/view','gp_day_right_027','视角变化'),('gardens-point/night','gp_night_right_068','昼夜变化')]),
('both','GARDENS POINT','视角与昼夜同时变化，两个模型都可能漏检',
 '200 次查询中，158 次两个模型的首位都未命中。扩大到前十名后，仍有 38 次两个模型都未命中。',
 [('gardens-point/both','gp_night_right_047','单方命中'),('gardens-point/both','gp_night_right_025','双方漏检')])]
navy='#102d41'
mute='#435e71'
green='#006e62'
red='#b43e21'
@lru_cache(None)
def font(n,b):
    return ImageFont.truetype(str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/('msyhbd.ttc' if b else 'msyh.ttc')),n)
for num,(file,tag,title,sub,rows) in enumerate(pages,1):
    im=Image.new('RGB',(1920,1080),'#f5f7f8')
    d=ImageDraw.Draw(im)
    def text(x,y,s,n,col=navy,b=False,anchor='lm'):
        d.text((x,y),s,font=font(n,b),fill=col,anchor=anchor)
    text(62,43,f'视觉地点识别    /    {tag}',24,green,True)
    text(1856,43,f'{num:02}   /   04',24,mute,True,'rm')
    text(60,106,title,48,navy,True)
    text(62,167,sub,27,mute)
    for j,name in enumerate(['查询图','正确参考图示例' if num==1 else '指定参考图','DINOv2 · 首位结果','ResNet50 · 首位结果']):
        text(64+452*j,231,name,27,navy,True)
    for i,(g,q,desc) in enumerate(rows):
        c=cases[g,q]
        assert c in errors
        y=262+i*377
        for j,p in enumerate(c['paths']):
            x=64+452*j
            d.rectangle((x,y,x+435,y+300),fill='#dfe6e9')
            with Image.open(ROOT/p) as img:
                pic=ImageOps.contain(ImageOps.exif_transpose(img).convert('RGB'),(436,301),Image.Resampling.LANCZOS)
                im.paste(pic,(x+(436-pic.width)//2,y+(301-pic.height)//2))
            s=c['names'][j]
            side=desc if j==0 else ('' if j==1 else rank(c['ranks'][j-2]))
            color=mute if j<2 else green if c['ranks'][j-2]==1 else red
            n=24
            while font(n,False).getlength(s)+font(23,True).getlength(side)>425:n-=1
            text(x,y+331,s,n)
            text(x+435,y+331,side,23,color,True,'rm')
            if j>=2:d.rectangle((x,y+297,x+435,y+301),fill=color)
    d.line((64,1010,1856,1010),fill='#c8d4db',width=2)
    note='校园按地点判定，示例选同方向 A 轮照片。命中同一地点的其他角度也算正确。' if num==1 else '按指定参考图严格匹配。' + ('相邻帧不算命中。' if num>2 else '')
    text(64,1044,note+'  排名表示正确结果首次出现的位置。',22,mute)
    im.save(OUT/(file+'.png'))
template=(HERE/'cases_template.html').read_text(encoding='utf8')
(OUT/'index.html').write_text(template.replace('__DATA__',json.dumps(errors,ensure_ascii=False)),encoding='utf8')
