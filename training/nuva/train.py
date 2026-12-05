"""GPU LoRA training for the current text Qwen. Never replaces the running GGUF."""
import argparse,json,hashlib
from pathlib import Path

SYSTEM='Ты — Нува, помощница Nuvora. Отвечай грамотным естественным русским языком, ясно и по делу. Не выдумывай факты и выполненные действия. Если данных мало, укажи это. Текстовая модель не видит изображения без отдельного инструмента.'


def load(path):
    rows=[json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    seen=set()
    for row in rows:
        if set(row)!={'question','answer'} or not all(isinstance(row[k],str) and row[k].strip() for k in row):raise ValueError('Нужны непустые question и answer.')
        key=' '.join(row['question'].casefold().split())
        if key in seen:raise ValueError('Повтор вопроса в наборе.')
        seen.add(key)
    return rows


def token_ids(value):
    # Transformers may return either a list or BatchEncoding depending on version.
    from collections.abc import Mapping
    if isinstance(value,Mapping):value=value['input_ids']
    if hasattr(value,'tolist'):value=value.tolist()
    if value and isinstance(value[0],list):
        if len(value)!=1:raise ValueError('Ожидался один пример, не пакет.')
        value=value[0]
    return list(value)


def generation_inputs(tokenizer,messages,device):
    from collections.abc import Mapping
    value=tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_dict=True,return_tensors='pt')
    if isinstance(value,Mapping):return {key:val.to(device) for key,val in value.items()}
    return {'input_ids':value.to(device)}


def encode(tokenizer,row):
    prompt=[{'role':'system','content':SYSTEM},{'role':'user','content':row['question']}]
    prefix=token_ids(tokenizer.apply_chat_template(prompt,tokenize=True,add_generation_prompt=True,return_dict=False))
    full=token_ids(tokenizer.apply_chat_template(prompt+[{'role':'assistant','content':row['answer']}],tokenize=True,return_dict=False))
    if full[:len(prefix)]!=prefix:raise ValueError('Шаблон модели не поддерживает корректную маску ответа.')
    if len(full)>1536:raise ValueError('Пример длиннее 1536 токенов. Сократите его без потери смысла.')
    return {'input_ids':full,'attention_mask':[1]*len(full),'labels':[-100]*len(prefix)+full[len(prefix):]}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--model',default='Qwen/Qwen2.5-0.5B-Instruct');parser.add_argument('--output',default='nuva-ru-adapter');parser.add_argument('--check-only',action='store_true');args=parser.parse_args()
    folder=Path(__file__).parent;train=load(folder/'ru_train.jsonl');evaluation=load(folder/'ru_eval.jsonl')
    if set(r['question'].casefold().strip() for r in train)&set(r['question'].casefold().strip() for r in evaluation):raise ValueError('Обучение и оценка пересекаются.')
    print(f'Обучение: {len(train)}, отдельная оценка: {len(evaluation)}. Это стартовый набор, не доказательство улучшения русского.')
    if args.check_only:return
    import torch
    if not torch.cuda.is_available():raise SystemExit('Нужна GPU. Не запускайте обучение на рабочем VPS с сайтом; используйте Colab с T4.')
    from transformers import AutoTokenizer,AutoModelForCausalLM,TrainingArguments,Trainer,DataCollatorForSeq2Seq
    from peft import LoraConfig,get_peft_model
    from datasets import Dataset
    tokenizer=AutoTokenizer.from_pretrained(args.model);tokenizer.pad_token=tokenizer.eos_token
    model=AutoModelForCausalLM.from_pretrained(args.model,dtype=torch.float16).cuda()
    def answers(current):
        current.eval();result=[]
        for row in evaluation:
            batch=generation_inputs(tokenizer,[{'role':'system','content':SYSTEM},{'role':'user','content':row['question']}],current.device)
            with torch.no_grad():out=current.generate(**batch,max_new_tokens=192,do_sample=False,pad_token_id=tokenizer.eos_token_id)
            result.append(tokenizer.decode(out[0][batch['input_ids'].shape[-1]:],skip_special_tokens=True))
        return result
    before=answers(model)
    model=get_peft_model(model,LoraConfig(r=8,lora_alpha=16,lora_dropout=.05,task_type='CAUSAL_LM',target_modules=['q_proj','k_proj','v_proj','o_proj']))
    for param in model.parameters():
        if param.requires_grad:param.data=param.data.float()
    model.config.use_cache=False;model.gradient_checkpointing_enable();model.enable_input_require_grads()
    train_ds=Dataset.from_list([encode(tokenizer,row) for row in train]);eval_ds=Dataset.from_list([encode(tokenizer,row) for row in evaluation])
    opts=TrainingArguments(output_dir=args.output,per_device_train_batch_size=1,per_device_eval_batch_size=1,gradient_accumulation_steps=4,num_train_epochs=1,
        learning_rate=5e-5,warmup_ratio=.05,lr_scheduler_type='cosine',fp16=True,logging_steps=5,save_strategy='no',report_to=[],seed=42)
    trainer=Trainer(model=model,args=opts,train_dataset=train_ds,eval_dataset=eval_ds,data_collator=DataCollatorForSeq2Seq(tokenizer,label_pad_token_id=-100,padding=True))
    loss_before=trainer.evaluate()['eval_loss'];trainer.train();loss_after=trainer.evaluate()['eval_loss']
    output=Path(args.output);output.mkdir(parents=True,exist_ok=True);model.save_pretrained(output);tokenizer.save_pretrained(output)
    model.config.use_cache=True;after=answers(model)
    comparison=[dict(question=row['question'],reference=row['answer'],before=old,after=new) for row,old,new in zip(evaluation,before,after)]
    (output/'comparison.json').write_text(json.dumps(comparison,ensure_ascii=False,indent=2))
    (output/'metrics.json').write_text(json.dumps({'model':args.model,'eval_loss_before':loss_before,'eval_loss_after':loss_after,
        'train_examples':len(train),'eval_examples':len(evaluation),'training_sha256':hashlib.sha256((folder/'ru_train.jsonl').read_bytes()).hexdigest()},indent=2))
    print('Адаптер и сравнение сохранены. Снижение loss не доказывает грамотность. Прочитайте ответы до/после; рабочая модель не заменена.')

if __name__=='__main__':main()
