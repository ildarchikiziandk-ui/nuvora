package pro.nuvora.os;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;

/** Flat, cached line icons. No gradients, shadows or ongoing animation. */
final class SoftIcons {
    static final int NUVORA=0,CAMERA=1,FILES=2,SETTINGS=3,BROWSER=4,CALCULATOR=5,
        CLOCK=6,INSTALL=7,PHONE=8,MESSAGES=9,PHOTOS=10,APPS=11,CALENDAR=12,STOPWATCH=13,STORE=14;
    private final Bitmap[][] cache=new Bitmap[2][15];
    void draw(Canvas c,int kind,float cx,float y,float size,boolean dark,Paint output){
        int t=dark?1:0;if(cache[t][kind]==null)cache[t][kind]=create(kind,dark);
        output.clearShadowLayer();output.setColorFilter(null);output.setShader(null);output.setAlpha(255);
        c.drawBitmap(cache[t][kind],null,new RectF(cx-size/2,y,cx+size/2,y+size),output);
    }
    private static void line(Canvas c,Paint p,float x,float y,float xx,float yy){c.drawLine(x,y,xx,yy,p);}
    private static void box(Canvas c,Paint p,float l,float t,float r,float b,float radius){c.drawRoundRect(new RectF(l,t,r,b),radius,radius,p);}
    private static Bitmap create(int kind,boolean dark){
        Bitmap bitmap=Bitmap.createBitmap(128,128,Bitmap.Config.ARGB_8888);Canvas c=new Canvas(bitmap);
        Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);boolean brand=kind==NUVORA;
        int[] colors={0xffb5562f,0xff79688f,0xffaa7b38,0xff6c7c8a,0xff527e9c,0xffaf725c,0xff658b7c,0xff82749e,0xff4e8a70,0xff587f9d,0xff9b6b88,0xff817b72,0xffaf6962,0xff688ca0,0xff73865c};
        p.setColor(colors[kind]);
        c.drawCircle(64,64,54,p);if(brand)return bitmap;
        p.setColor(0xfffffaf3);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(3.4f);p.setStrokeCap(Paint.Cap.ROUND);p.setStrokeJoin(Paint.Join.ROUND);
        if(kind==CAMERA){box(c,p,32,44,96,86,8);box(c,p,46,36,65,44,3);c.drawCircle(64,65,13,p);}
        else if(kind==FILES){Path f=new Path();f.moveTo(33,49);f.lineTo(33,40);f.lineTo(55,40);f.lineTo(64,49);f.lineTo(95,49);f.lineTo(95,87);f.lineTo(33,87);f.close();c.drawPath(f,p);}
        else if(kind==SETTINGS){c.drawCircle(64,64,23,p);c.drawCircle(64,64,8,p);for(int i=0;i<8;i++){double a=i*Math.PI/4;line(c,p,64+(float)Math.cos(a)*24,64+(float)Math.sin(a)*24,64+(float)Math.cos(a)*30,64+(float)Math.sin(a)*30);}}
        else if(kind==BROWSER){c.drawCircle(64,64,29,p);c.drawOval(new RectF(51,35,77,93),p);line(c,p,36,64,92,64);}
        else if(kind==CALCULATOR){box(c,p,40,32,88,96,7);line(c,p,48,49,80,49);line(c,p,50,65,58,65);line(c,p,54,61,54,69);line(c,p,70,65,78,65);line(c,p,50,82,58,82);line(c,p,70,79,78,79);line(c,p,70,85,78,85);}
        else if(kind==CLOCK){c.drawCircle(64,64,29,p);line(c,p,64,44,64,64);line(c,p,64,64,79,72);}
        else if(kind==INSTALL){line(c,p,64,34,64,76);line(c,p,50,62,64,76);line(c,p,64,76,78,62);Path f=new Path();f.moveTo(37,79);f.lineTo(37,91);f.lineTo(91,91);f.lineTo(91,79);c.drawPath(f,p);}
        else if(kind==PHONE){Path f=new Path();f.moveTo(40,35);f.cubicTo(23,48,49,91,81,94);f.lineTo(93,80);f.lineTo(77,67);f.lineTo(67,76);f.quadTo(51,68,48,53);f.lineTo(57,46);f.close();c.drawPath(f,p);}
        else if(kind==MESSAGES){Path f=new Path();f.moveTo(35,38);f.lineTo(93,38);f.lineTo(93,80);f.lineTo(58,80);f.lineTo(36,94);f.lineTo(39,80);f.lineTo(35,80);f.close();c.drawPath(f,p);line(c,p,47,54,81,54);line(c,p,47,65,71,65);}
        else if(kind==PHOTOS){box(c,p,33,35,95,93,6);c.drawCircle(77,51,5,p);Path f=new Path();f.moveTo(34,82);f.lineTo(52,60);f.lineTo(70,81);f.lineTo(82,69);f.lineTo(94,82);c.drawPath(f,p);}
        else if(kind==CALENDAR){box(c,p,35,39,93,94,6);line(c,p,35,54,93,54);line(c,p,49,32,49,46);line(c,p,79,32,79,46);p.setStyle(Paint.Style.FILL);for(int i=0;i<6;i++)c.drawCircle(49+(i%3)*15,67+(i/3)*15,2.5f,p);}
        else if(kind==STOPWATCH){c.drawCircle(64,70,25,p);line(c,p,64,45,64,34);line(c,p,55,32,73,32);line(c,p,64,70,75,59);line(c,p,85,48,92,41);}
        else if(kind==STORE){box(c,p,37,48,91,94,5);c.drawArc(new RectF(49,29,79,67),180,180,false,p);line(c,p,64,62,64,82);line(c,p,56,74,64,82);line(c,p,64,82,72,74);}
        else{p.setStyle(Paint.Style.FILL);for(int i=0;i<9;i++)c.drawCircle(44+(i%3)*20,44+(i/3)*20,3.5f,p);}
        return bitmap;
    }
}
