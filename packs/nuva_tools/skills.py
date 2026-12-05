"""Explicit tool offers, never a claim that an artifact or execution already exists."""
import re
SKILLS={
 'docx':{'label':'Word','rules':'Сначала черновик, затем реальный DOCX. Не выдумывать ссылки и факты.'},
 'pptx':{'label':'Презентация','rules':'Разделы, читаемый текст, ограниченная плотность. Создать настоящий PPTX.'},
 'py':{'label':'Python','rules':'Показать код. Выполнять только по явной кнопке в изолированной среде.'}}

def offer(question):
    if not re.search(r'\b(?:создай|сделай|подготовь|напиши|сгенерируй)\b',question,re.I):return None
    for kind,pattern in (('pptx',r'презентац|powerpoint|pptx'),('docx',r'документ|ворд|\bword\b|docx'),('py',r'питон|\bpython\b')):
        if re.search(pattern,question,re.I):
            return {'text':'Для этой задачи есть мастерская Нувы. Там можно подготовить и проверить черновик, а затем создать настоящий файл. Python запускается только по отдельной кнопке.',
                    'links':[{'url':'/ai/workshop?kind='+kind,'title':'Открыть: '+SKILLS[kind]['label']}],'tips':[],'found':True,'ai':False}
    return None
