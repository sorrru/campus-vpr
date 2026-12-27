"""Plot actual SIFT correspondences for two cross-view queries."""
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from local_match import ROOT, HERE, resized
from prepare import inputs, OUT, read
from rerank import rerank

FONT = Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"
NAVY, TEAL, GRAY = "#102F49","#00796E","#425E73"
images,refs,groups = inputs()
pred = {r["query_id"]:r for r in read(OUT/"predictions.csv")
        if r["model"]=="dinov2-small" and r["condition"]=="cross"}
names = {r["place_id"]:r["place_name"] for r in read(ROOT/"direction-a/places.csv")}


def plot(q):
    page = Image.new("RGB",(1920,1080),"#F5F8FA")
    d = ImageDraw.Draw(page)

    def text(x,y,s,size=26,c=NAVY,bold=False):
        font=ImageFont.truetype(str(FONT/("msyhbd.ttc" if bold else "msyh.ttc")),size)
        d.text((x,y),s,font=font,fill=c,anchor="lm")

    def put(im,x,y):
        w,h=im.size
        scale=min(540/w,350/h)
        width,height=round(w*scale),round(h*scale)
        left,top=x+(540-width)//2,y+(350-height)//2
        page.paste(im.resize((width,height),Image.Resampling.LANCZOS),(left,top))
        return lambda p:(left+round(p[0]*scale),top+round(p[1]*scale))

    with Image.open(ROOT/"direction-a"/images[q]["path"]) as image:
        result=rerank(image,groups["dinov2-small","cross",q],
                      {"threshold":float(pred[q]["threshold"])},evidence=True)
        query=resized(image)
    if result["final_place"]!=pred[q]["E6"] or not result["triggered"]:
        raise ValueError(q)
    ok=result["final_place"]==pred[q]["truth"]
    text(65,52,"CAMPUS VPR    /    DINOv2    +    SIFT    +    RANSAC",25,TEAL,True)
    text(65,117,"跨视角检索    /    "+("几何验证纠正了首位预测" if ok else "局部证据未能纠正首位预测"),48,NAVY,True)
    text(65,181,f'{q}    ·    真值 {names[pred[q]["truth"]]}    ·    地点分差 {result["gap"]:.4f}    ·    触发阈值 {result["threshold"]:.4f}',27,GRAY)
    for j,r in enumerate(sorted(result["candidates"],key=lambda t:t["old_rank"])[:2]):
        y=222+j*392
        d.rounded_rectangle((56,y,1864,y+375),16,fill="white")
        source=put(query,75,y+12)
        with Image.open(ROOT/r["reference_path"]) as ref:
            target=put(resized(ref),656,y+12)
        lines=[(source(p),target(t)) for p,t,m in zip(r["points_query"],r["points_reference"],r["mask"]) if m]
        for a,b in lines[::max(1,(len(lines)+19)//20)]:
            d.line([a,b],fill="#062C3D",width=5)
            d.line([a,b],fill="#46FFD3",width=2)
            for x,z in (a,b):
                d.ellipse((x-5,z-5,x+5,z+5),fill="#FFCE55",outline=NAVY)
        text(1240,y+54,r["reference_id"]+"    "+names[r["place_id"]],30,NAVY,True)
        text(1240,y+122,f'原第 {r["old_rank"]} 名    →    重排第 {r["new_rank"]} 名',34,TEAL,True)
        text(1240,y+195,f'匹配 {r["matches"]} 对     内点 {r["inliers"]} 对     内点率 {r["inlier_ratio"]:.1%}')
        text(1240,y+255,f'余弦相似度 {float(r["similarity"]):.4f}     局部分 {r["local_score"]:.4f}')
        text(1240,y+319,f'综合得分 {r["final_score"]:.4f}',30,NAVY,True)
    text(65,1042,"左图为查询，右图为参考。每组最多显示 20 对几何内点。内点少于 8 对或内点率低于 25% 时，局部分记为零。",24,GRAY)
    folder=HERE/"figures"
    folder.mkdir(exist_ok=True)
    page.save(folder/(q+".png"))


if __name__=="__main__":
    for case in ("P17_B_left","P06_C_right"):
        plot(case)
