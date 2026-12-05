"""Deterministic document rendering: no generated Python, macros or remote images."""
from io import BytesIO
import re

MAX_CONTENT=18000

def blocks(content):
    return [p.strip() for p in re.split(r'\n\s*\n',content.strip()) if p.strip()]


def render(kind,title,content):
    if kind not in ('docx','pptx','py'):raise ValueError('Неизвестный формат.')
    if not title.strip() or len(title)>120 or not content.strip() or len(content)>MAX_CONTENT:
        raise ValueError('Нужны заголовок и текст не длиннее 18 000 символов.')
    if kind=='py':return content.encode('utf-8')
    output=BytesIO()
    if kind=='docx':
        from docx import Document
        from docx.shared import Pt,Cm
        doc=Document();section=doc.sections[0]
        section.top_margin=section.bottom_margin=Cm(2);section.left_margin=section.right_margin=Cm(2.2)
        normal=doc.styles['Normal'];normal.font.name='Calibri';normal.font.size=Pt(12)
        doc.add_heading(title,0)
        for block in blocks(content):
            for line in block.splitlines():
                if line.startswith('#'):doc.add_heading(line.lstrip('# ').strip(),level=min(3,len(line)-len(line.lstrip('#'))))
                elif line.startswith(('- ','• ')):doc.add_paragraph(line[2:],style='List Bullet')
                else:doc.add_paragraph(line)
        doc.save(output)
    else:
        from pptx import Presentation
        from pptx.util import Inches,Pt
        from pptx.dml.color import RGBColor
        prs=Presentation();prs.slide_width=Inches(13.333);prs.slide_height=Inches(7.5)
        def slide(heading,body,index):
            item=prs.slides.add_slide(prs.slide_layouts[6]);item.background.fill.solid();item.background.fill.fore_color.rgb=RGBColor.from_string('F6F1E8')
            def text(x,y,w,h,value,size,color,bold=False):
                frame=item.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h)).text_frame
                frame.word_wrap=True;p=frame.paragraphs[0];p.text=value
                p.font.name='Arial';p.font.size=Pt(size);p.font.bold=bold;p.font.color.rgb=RGBColor.from_string(color)
            text(.8,.65,11.7,1.2,heading,34,'302820',True)
            text(.85,2,11.5,4.4,body,23,'302820')
            text(.85,6.85,10,.3,'Nuvora · Нува',11,'B5562F');text(12,6.85,.5,.3,str(index),11,'B5562F')
        slide(title,'Подготовлено в мастерской Нувы',1)
        pages=[]
        for block in blocks(content):
            lines=block.splitlines();full_heading=lines[0].lstrip('# ').strip() if len(lines)>1 else title
            heading=full_heading[:100]
            body='\n'.join(lines[1:]) if len(lines)>1 else block
            if len(full_heading)>100:body=full_heading[100:]+'\n'+body
            # Bound slide density instead of shrinking text into illegibility.
            words=body.split();chunks=[];current=''
            for word in words:
                if len(current)+len(word)>550:chunks.append(current);current=''
                current+=((' ' if current else '')+word)
            if current:chunks.append(current)
            for chunk in chunks or ['']:pages.append((heading,chunk))
        if len(pages)>24:raise ValueError('Слишком много текста для 24 слайдов. Сократите материал.')
        for i,(heading,body) in enumerate(pages,2):slide(heading,body,i)
        prs.save(output)
    return output.getvalue()
