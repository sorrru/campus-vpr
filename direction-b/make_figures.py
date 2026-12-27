"""Render report figures from the published tables. Run with B's Pillow environment."""
import csv
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "figures"
OUT.mkdir(exist_ok=True)
FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
S = 2
ink, muted, teal, blue = "#102F49", "#445F72", "#00796E", "#285AB1"
pale, white, grid = "#E3F5F0", "#FFFFFF", "#D2DFE6"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def box(x,y,w,h,color,r=0):
    d.rounded_rectangle((x*S,y*S,(x+w)*S,(y+h)*S),r*S,fill=color)


def label(x,y,text,size=24,color=ink,bold=False,anchor="lm"):
    font = ImageFont.truetype(str(FONTS / ("msyhbd.ttc" if bold else "msyh.ttc")),size*S)
    d.text((x*S,y*S),text,font=font,anchor=anchor,fill=color)


def line(points,color=grid,width=2):
    d.line([(x*S,y*S) for x,y in points],fill=color,width=width*S)


def arrow(x,y,end):
    line([(x,y),(end,y)],teal,3)
    d.polygon([(end*S,y*S),((end-12)*S,(y-7)*S),((end-12)*S,(y+7)*S)],fill=teal)


def start(number,title,subtitle):
    global page,d
    page = Image.new("RGB",(1600*S,900*S),"#F5F8FA")
    d = ImageDraw.Draw(page)
    box(0,0,1600,9,teal)
    label(60,54,"CAMPUS VPR    /    DINOv2 SMALL",20,teal,True)
    label(1540,54,number,21,muted,True,"rm")
    label(58,114,title,45,ink,True)
    label(60,175,subtitle,24,muted)


def save(name,note):
    line([(60,819),(1540,819)])
    label(60,855,note,20,muted)
    page.save(OUT/(name+".png"))


def photo(path,x,y,w,h):
    with Image.open(path) as src:
        pic = ImageOps.exif_transpose(src).convert("RGB")
        pic.thumbnail((w*S,h*S),Image.Resampling.LANCZOS)
        page.paste(pic,(x*S+(w*S-pic.width)//2,y*S+(h*S-pic.height)//2))


def architecture():
    start("01    /    系统架构","校园视觉定位的建库与查询流程",
          "参考图与查询图共用 DINOv2 Small 编码器，系统按余弦相似度检索参考图，再关联校园地点。")
    for y,t,c,a,b in [(220,"离线建库",teal,"A 轮参考图","20 个地点 × 3 个方向"),
                      (491,"在线查询",blue,"单张查询图","上传照片或 B、C 轮照片")]:
        box(60,y,320,210,white,16)
        box(60,y,7,210,c,3)
        label(88,y+42,t,22,c,True)
        label(88,y+101,a,32,ink,True)
        label(88,y+160,b,21,muted)
        arrow(380,y+105,438)
    box(440,220,338,481,ink,18)
    label(609,269,"共享特征提取",28,white,True,"mm")
    for i,(name,detail) in enumerate([("图像预处理","224 × 224  ·  RGB 标准化"),
                                      ("DINOv2 Small","提取末层 CLS 向量"),
                                      ("L2 归一化","384 维单位向量")]):
        y=318+i*124
        line([(472,y),(746,y)],"#3E5B70")
        label(609,y+39,name,26,white,True,"mm")
        label(609,y+83,detail,21,"#B9E9E0",False,"mm")
    for y in (325,596):
        arrow(778,y,836)
    box(838,220,307,210,pale,16)
    box(838,491,307,210,pale,16)
    for y,title,a,b in [(220,"参考特征库","60 × 384 特征矩阵","缓存特征与参考图索引"),
                        (491,"余弦相似度检索","查询向量与 60 张图打分","按分数降序取 Top-K")]:
        label(992,y+48,title,27,teal,True,"mm")
        label(992,y+108,a,22,ink,False,"mm")
        label(992,y+155,b,21,muted,False,"mm")
    line([(992,430),(992,484)],teal,3)
    d.polygon([(984*S,477*S),(1000*S,477*S),(992*S,490*S)],fill=teal)
    line([(1145,596),(1174,596),(1174,325)],teal,3)
    for y,a,b,c in [(220,"批量评测","每张查询返回前 10 张","统计分时段 Recall@K"),
                    (491,"地图展示","首位预测与前五名投票","按地点 ID 标注校园地图")]:
        arrow(1174,y+105,1200)
        box(1202,y,338,210,white,16)
        label(1371,y+48,a,27,blue,True,"mm")
        label(1371,y+108,b,22,ink,False,"mm")
        label(1371,y+155,c,21,muted,False,"mm")
    label(60,763,"地点标签用于候选关联与命中判定。模型只接收图像像素，查询真值不参与相似度排序。",24,ink,True)
    save("architecture","校园 20 点正式版    /    60 张参考图，白天与傍晚各 60 张查询图。新上传照片即时检索。")


def retrieval():
    q = "P06_C_front"
    manifest = {r["image_id"]:r for r in rows(ROOT/"direction-a/images.csv")}
    places = {r["place_id"]:r for r in rows(ROOT/"direction-a/places.csv")}
    hits = sorted((r for r in rows(HERE/"campus-20/candidates.csv") if r["query_id"]==q),
                  key=lambda r:int(r["rank"]))[:5]
    if [r["place_id"] for r in hits] != ["P06","P06","P14","P18","P14"]:
        raise ValueError("The example ranking changed. Review the voting explanation.")
    start("02    /    单图检索","从傍晚照片到河东餐厅",
          "同一张查询图先与 60 张参考图比较，再取前五名。候选按照片排序，同一地点可以出现多次。")
    for x,w in ((60,395),(495,650),(1185,355)):
        box(x,218,w,575,white,16)
    for x,t in [(84,"01   查询图"),(520,"02   相似度排名"),(1209,"03   地图定位")]:
        label(x,259,t,25,teal,True)
    arrow(456,510,491)
    arrow(1146,510,1181)
    photo(ROOT/"direction-a"/manifest[q]["path"],80,309,355,268)
    label(85,624,q,28,ink,True)
    label(85,675,"C 轮傍晚  /  正面",23,muted)
    label(85,742,"DINOv2  →  384 维特征",24,blue,True)
    label(1120,259,"余弦相似度",19,muted,False,"rm")
    for i,r in enumerate(hits):
        y=342+98*i
        if i==0:
            box(508,y-48,623,96,pale,10)
        else:
            line([(521,y-49),(1118,y-49)])
        label(537,y,str(i+1),24,teal if i==0 else muted,True,"mm")
        photo(ROOT/r["reference_path"],567,y-41,110,82)
        label(699,y-17,r["place_id"]+"   "+places[r["place_id"]]["place_name"],23,ink,True)
        label(699,y+19,r["reference_id"],18,muted)
        score=float(r["similarity"])
        label(1114,y-15,f"{score:.4f}",25,teal if i==0 else ink,True,"rm")
        box(978,y+16,136,8,grid,4)
        box(978,y+16,round(score*136),8,teal if i==0 else blue,4)
    p=places[hits[0]["place_id"]]
    with Image.open(ROOT/"direction-a/campus-map.png") as m:
        x,y=int(p["map_x_px"]),int(p["map_y_px"])
        tile=m.crop((x-320,y-255,x+320,y+255)).resize((320*S,255*S))
        page.paste(tile,(1202*S,307*S))
    for rad,c in [(16,white),(12,"#C43620"),(4,white)]:
        d.ellipse(((1362-rad)*S,(434-rad)*S,(1362+rad)*S,(434+rad)*S),fill=c)
    label(1208,608,"P06   河东餐厅",30,ink,True)
    label(1208,661,"首位与投票均命中",23,teal,True)
    label(1208,711,"P06、P14 各得两票，",21,muted)
    label(1208,749,"P06 排名靠前，平票胜出。",21,muted)
    save("retrieval","数据来源    /    校园 20 点正式候选表与 A 方向校园底图。红点表示建筑位置，余弦相似度不代表命中概率。")


def comparison():
    start("03    /    参考视角消融","图库同为 40 张时，保留同方向照片的命中率更高",
          "每个地点保留两个方向。对每张查询，分别移除另外两个方向之一，取两次结果的平均值，与移除同方向比较。")
    data = {r["model"]:r for r in rows(HERE/"campus-20/view_ablation_summary.csv") if r["split"]=="all"}
    box(60,220,1480,565,white,18)
    for x,c,t in [(115,teal,"保留同方向"),(362,blue,"排除同方向")]:
        box(x,260,26,20,c,4)
        label(x+40,270,t,22,ink,True)
    label(1475,270,"两组差值",22,muted,True,"rm")
    for tick in range(0,101,20):
        x=380+8*tick
        line([(x,339),(x,712)])
        label(x,744,f"{tick}%",20,muted,False,"mm")
    for y,m,t in [(421,"dinov2-small","DINOv2 Small"),(625,"resnet50-v2","ResNet50")]:
        row=data[m]
        label(115,y,t,29,ink,True)
        for offset,k,c in [(-33,"kept_pct",teal),(33,"excluded_pct",blue)]:
            v=float(row[k])
            width=round(8*v)
            box(380,y+offset-24,width,48,c,5)
            label(360+width,y+offset,f"{v:.2f}%",24,white,True,"rm")
        label(1475,y,f"+{float(row['gap_pp']):.2f} 个百分点",26,teal,True,"rm")
    save("view_ablation","指标    /    Recall@1，每模型 120 张查询。两种保留方案复用相同查询，不增加独立样本数。")


if __name__ == "__main__":
    architecture()
    retrieval()
    comparison()
