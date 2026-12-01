package ru.nvra.app.browser;
import ru.nvra.app.R;
import android.content.Context;
import android.graphics.*;
import android.view.View;

/** Small monochrome chrome icons; all touch targets are at least 44dp. */
final class BrowserGlyph extends View {
    static final int SEARCH=0,TABS=1,MORE=2,BACK=3,CLOSE=4,PLUS=5,FORWARD=6,HOME=7,RELOAD=8,STAR=9,HISTORY=10,DOWNLOAD=11,SHARE=12,FIND=13,DESKTOP=14,SETTINGS=15,GLOBE=16,UP=17,DOWN=18;
    final Paint p=new Paint(3);int kind,color,count=1;
    BrowserGlyph(Context c,int kind,int color,String label){super(c);this.kind=kind;this.color=color;setContentDescription(label);setFocusable(true);}
    void count(int value){count=value;setContentDescription("Вкладки: "+value);invalidate();}
    @Override protected void onDraw(Canvas canvas){super.onDraw(canvas);canvas.save();float scale=getResources().getDisplayMetrics().density;canvas.translate((getWidth()-24*scale)/2,(getHeight()-24*scale)/2);canvas.scale(scale,scale);p.setColor(color);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(1.7f);p.setStrokeCap(Paint.Cap.ROUND);p.setStrokeJoin(Paint.Join.ROUND);
        if(kind==SEARCH||kind==FIND){canvas.drawCircle(10,10,6.5f,p);line(canvas,15,15,21,21);}
        else if(kind==TABS){canvas.drawRoundRect(new RectF(3,3,21,21),4,4,p);p.setStyle(Paint.Style.FILL);p.setTypeface(Typeface.create("sans-serif-medium",0));p.setTextSize(11);p.setTextAlign(Paint.Align.CENTER);canvas.drawText(Integer.toString(count),12,16,p);p.setTextAlign(Paint.Align.LEFT);}
        else if(kind==MORE){p.setStyle(Paint.Style.FILL);for(int y=5;y<=19;y+=7)canvas.drawCircle(12,y,1.6f,p);}
        else if(kind==BACK||kind==FORWARD){float x=kind==BACK?8:16,xx=24-x;line(canvas,xx,5,x,12);line(canvas,x,12,xx,19);}
        else if(kind==CLOSE){line(canvas,6,6,18,18);line(canvas,18,6,6,18);}
        else if(kind==PLUS){line(canvas,12,4,12,20);line(canvas,4,12,20,12);}
        else if(kind==HOME){Path path=new Path();path.moveTo(3,11);path.lineTo(12,3);path.lineTo(21,11);path.lineTo(21,21);path.lineTo(15,21);path.lineTo(15,14);path.lineTo(9,14);path.lineTo(9,21);path.lineTo(3,21);path.close();canvas.drawPath(path,p);}
        else if(kind==RELOAD){canvas.drawArc(new RectF(4,4,20,20),45,290,false,p);line(canvas,20,3,20,9);line(canvas,14,8,20,9);}
        else if(kind==STAR){Path path=new Path();for(int i=0;i<10;i++){double a=-Math.PI/2+i*Math.PI/5;float r=i%2==0?10:4.8f;float x=12+(float)Math.cos(a)*r,y=12+(float)Math.sin(a)*r;if(i==0)path.moveTo(x,y);else path.lineTo(x,y);}path.close();canvas.drawPath(path,p);}
        else if(kind==HISTORY){canvas.drawCircle(12,12,9,p);line(canvas,12,6,12,12);line(canvas,12,12,17,15);}
        else if(kind==DOWNLOAD){line(canvas,12,3,12,16);line(canvas,7,11,12,16);line(canvas,12,16,17,11);Path path=new Path();path.moveTo(4,17);path.lineTo(4,21);path.lineTo(20,21);path.lineTo(20,17);canvas.drawPath(path,p);}
        else if(kind==SHARE){canvas.drawCircle(5,12,3,p);canvas.drawCircle(19,5,3,p);canvas.drawCircle(19,19,3,p);line(canvas,8,11,16,6);line(canvas,8,13,16,18);}
        else if(kind==DESKTOP){canvas.drawRoundRect(new RectF(2,3,22,17),2,2,p);line(canvas,12,17,12,22);line(canvas,7,22,17,22);}
        else if(kind==SETTINGS){canvas.drawCircle(12,12,8,p);canvas.drawCircle(12,12,3,p);}
        else if(kind==GLOBE){canvas.drawCircle(12,12,9,p);canvas.drawOval(new RectF(8,3,16,21),p);line(canvas,3,12,21,12);}
        else if(kind==UP||kind==DOWN){float y=kind==UP?8:16,yy=24-y;line(canvas,5,yy,12,y);line(canvas,12,y,19,yy);}
        canvas.restore();
    }
    void line(Canvas c,float x,float y,float xx,float yy){c.drawLine(x,y,xx,yy,p);}
    @Override public boolean performClick(){super.performClick();return true;}
}
