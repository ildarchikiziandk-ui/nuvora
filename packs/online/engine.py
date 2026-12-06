"""Deterministic server-authoritative rules; clients send only a move, never a board."""
KINDS={'gomoku':'Гомоку','reversi':'Реверси','nim':'Ним','dots':'Точки и квадраты'}

def initial(kind):
    s={'kind':kind,'turn':1,'winner':0,'scores':[0,0]}
    if kind=='nim':s['board']=[3,5,7]
    elif kind=='gomoku':s['board']=[0]*225
    elif kind=='dots':s.update(board=[0]*24,cells=[0]*9)
    elif kind=='reversi':
        s['board']=[0]*64
        for i,v in [(27,2),(28,1),(35,1),(36,2)]:s['board'][i]=v
    else:raise ValueError('Неизвестная игра')
    return s


def flips(board,index,player):
    if not 0<=index<64 or board[index]:return []
    row,col=divmod(index,8);out=[]
    for dr,dc in ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)):
        r,c=row+dr,col+dc;line=[]
        while 0<=r<8 and 0<=c<8 and board[r*8+c]==3-player:
            line.append(r*8+c);r+=dr;c+=dc
        if line and 0<=r<8 and 0<=c<8 and board[r*8+c]==player:out+=line
    return out


def move(state,index,amount=1):
    if type(index) is not int or type(amount) is not int or state['winner']:raise ValueError('Недопустимый ход')
    import copy
    s=copy.deepcopy(state);b=s['board'];p=s['turn'];kind=s['kind'];again=False
    if kind=='nim':
        if not 0<=index<3 or not 1<=amount<=b[index]:raise ValueError('Выберите непустую кучку и число фишек')
        b[index]-=amount
        if not any(b):s['winner']=p
    elif kind=='gomoku':
        if not 0<=index<225 or b[index]:raise ValueError('Клетка занята')
        b[index]=p;r,c=divmod(index,15)
        for dr,dc in ((0,1),(1,0),(1,1),(1,-1)):
            n=1
            for sign in (-1,1):
                rr,cc=r+dr*sign,c+dc*sign
                while 0<=rr<15 and 0<=cc<15 and b[rr*15+cc]==p:n+=1;rr+=dr*sign;cc+=dc*sign
            if n>=5:s['winner']=p
        if not s['winner'] and all(b):s['winner']=3
    elif kind=='reversi':
        changed=flips(b,index,p)
        if not changed:raise ValueError('Этот ход не переворачивает фишки')
        b[index]=p
        for i in changed:b[i]=p
        if not any(flips(b,i,3-p) for i in range(64)):
            again=any(flips(b,i,p) for i in range(64))
            if not again:
                s['scores']=[b.count(1),b.count(2)];a,z=s['scores'];s['winner']=1 if a>z else 2 if z>a else 3
    elif kind=='dots':
        if not 0<=index<24 or b[index]:raise ValueError('Линия уже проведена')
        b[index]=p
        for r in range(3):
            for c in range(3):
                cell=r*3+c
                if not s['cells'][cell] and all(b[i] for i in (r*3+c,(r+1)*3+c,12+r*4+c,12+r*4+c+1)):
                    s['cells'][cell]=p;s['scores'][p-1]+=1;again=True
        if all(s['cells']):
            a,z=s['scores'];s['winner']=1 if a>z else 2 if z>a else 3
    if not again:s['turn']=3-p
    return s
