from pptx import Presentation
p=Presentation(r"D:\Incubator\agentflow_系统功能与核心优势_对比实证.pptx"); W,H=p.slide_width,p.slide_height
mins=[]; off=[]; runs=0; pics=0
for si,s in enumerate(p.slides,1):
    for sh in s.shapes:
        try:
            if sh.left<0 or sh.top<0 or sh.left+sh.width>W+1000 or sh.top+sh.height>H+1000: off.append((si,sh.name))
        except Exception: pass
        if sh.shape_type==13: pics+=1
        if sh.has_text_frame:
            for para in sh.text_frame.paragraphs:
                for r in para.runs:
                    if r.text.strip():
                        sz=r.font.size.pt if r.font.size else 999; runs+=1; mins.append((si,sz,r.text[:18]))
mins.sort(key=lambda x:x[1])
print("final audit: slides",len(p.slides),"| text runs",runs,"| min font pt",mins[0][1],"| below14",sum(1 for m in mins if m[1]<14),"| off-slide",len(off),"| pictures",pics)
print("smallest:",mins[:4]); print("off:",off[:5])
