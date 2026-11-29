package pro.nuvora.os;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;

/** Static icon artwork. At most 24 small bitmaps; no animation or render loop. */
final class SoftIcons {
    static final int NUVORA=0, CAMERA=1, FILES=2, SETTINGS=3, BROWSER=4, CALCULATOR=5,
            CLOCK=6, INSTALL=7, PHONE=8, MESSAGES=9, PHOTOS=10, APPS=11;
    private final Bitmap[][] cache=new Bitmap[2][12];
    void draw(Canvas canvas,int kind,float cx,float top,float size,boolean dark,Paint output) {
        int theme=dark?1:0;
        if(cache[theme][kind]==null)cache[theme][kind]=create(kind,dark);
        output.setColorFilter(null);output.setShader(null);output.setAlpha(255);
        canvas.drawBitmap(cache[theme][kind],null,new RectF(cx-size/2,top,cx+size/2,top+size),output);
    }
    private static void fill(Paint p,int color) {
        p.clearShadowLayer();p.setShader(null);p.setAlpha(255);p.setColor(color);p.setStyle(Paint.Style.FILL);
    }
    private static void stroke(Paint p,int color,float width) {
        fill(p,color);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(width);p.setStrokeCap(Paint.Cap.ROUND);
    }
    private static void round(Canvas c,Paint p,float l,float t,float r,float b,float radius) {
        c.drawRoundRect(new RectF(l,t,r,b),radius,radius,p);
    }
    private static Bitmap create(int kind,boolean dark) {
        Bitmap image=Bitmap.createBitmap(128,128,Bitmap.Config.ARGB_8888);
        Canvas c=new Canvas(image);Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
        boolean terra=kind==NUVORA||kind==INSTALL;
        int top=terra?(dark?0xffba704c:0xffd48759):(dark?0xff514439:0xfffff6e8);
        int bottom=terra?(dark?0xff814127:0xffab4c28):(dark?0xff302721:0xffe4ceb6);
        fill(p,bottom);p.setShadowLayer(7,1,6,dark?0x80000000:0x365f3821);
        round(c,p,12,9,116,113,29);
        p.clearShadowLayer();p.setShader(new LinearGradient(20,12,105,114,top,bottom,Shader.TileMode.CLAMP));
        round(c,p,12,9,116,113,29);
        p.setShader(new LinearGradient(18,10,110,111,0xefffffff,0x0fffffff,Shader.TileMode.CLAMP));
        p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(1.2f);round(c,p,13,10,115,112,28);
        int ink=dark?0xfff3ddc4:0xff67442d, cream=dark?0xffd7b596:0xfffff7eb;
        if(kind==NUVORA)return image; // The original Nuvora logo is drawn by HomeView.
        if(kind==CAMERA) {
            fill(p,dark?0xff9b785e:0xffe7c4a0);p.setShadowLayer(3,0,3,0x55462a19);
            c.drawCircle(64,64,32,p);fill(p,cream);c.drawCircle(64,64,30,p);
            p.setShader(new RadialGradient(57,54,31,new int[]{0xffb18b67,0xff523626,0xff201a16},null,Shader.TileMode.CLAMP));
            c.drawCircle(64,64,25,p);fill(p,0x60ffffff);c.drawCircle(56,55,7,p);
            fill(p,0xffbb683d);c.drawCircle(96,29,4,p);
        } else if(kind==FILES) {
            fill(p,dark?0xffa8764c:0xffe7ba88);p.setShadowLayer(4,1,4,0x454c2e18);
            round(c,p,33,38,66,58,8);round(c,p,29,49,101,91,9);
            p.clearShadowLayer();p.setShader(new LinearGradient(30,47,89,94,cream,dark?0xffa3714d:0xffd6a474,Shader.TileMode.CLAMP));
            round(c,p,29,46,101,89,9);stroke(p,0x70ffffff,1.5f);c.drawLine(37,50,92,50,p);
        } else if(kind==SETTINGS) {
            Path gear=new Path();
            for(int i=0;i<40;i++){double a=-Math.PI/2+i*Math.PI/20;float r=(i%4==0||i%4==3)?31:25;
                float x=64+(float)Math.cos(a)*r,y=62+(float)Math.sin(a)*r;if(i==0)gear.moveTo(x,y);else gear.lineTo(x,y);}
            gear.close();fill(p,0xffad7c56);p.setShadowLayer(3,1,4,0x554a2b17);
            p.setShader(new LinearGradient(40,30,90,94,dark?0xffdaa97c:0xffd0a077,0xff98623e,Shader.TileMode.CLAMP));c.drawPath(gear,p);
            fill(p,cream);c.drawCircle(64,62,14,p);stroke(p,0x90ffffff,2);c.drawCircle(64,62,17,p);
        } else if(kind==BROWSER) {
            fill(p,ink);p.setShadowLayer(4,2,4,0x354b2e1d);
            p.setShader(new RadialGradient(52,45,43,cream,dark?0xff9b6845:0xffc58b59,Shader.TileMode.CLAMP));c.drawCircle(64,63,28,p);
            c.save();c.rotate(-24,64,64);stroke(p,dark?0xffe7bd8b:0xffb77543,4);c.drawOval(new RectF(25,53,104,79),p);
            stroke(p,cream,1.6f);c.drawArc(new RectF(25,53,104,79),0,180,false,p);c.restore();
        } else if(kind==CALCULATOR) {
            for(int i=0;i<4;i++){float x=30+(i%2)*37,y=29+(i/2)*36;
                fill(p,i==3?0xffc57543:cream);p.setShadowLayer(3,0,3,0x354e2f1d);round(c,p,x,y,x+31,y+30,9);
                stroke(p,i==3?0xfffff5e8:ink,2.8f);float cx=x+15.5f,cy=y+15;
                if(i==2){c.drawLine(cx-5,cy-5,cx+5,cy+5,p);c.drawLine(cx-5,cy+5,cx+5,cy-5,p);}
                else{c.drawLine(cx-6,cy+(i==3?-3:0),cx+6,cy+(i==3?-3:0),p);
                    if(i==0)c.drawLine(cx,cy-6,cx,cy+6,p);if(i==3)c.drawLine(cx-6,cy+4,cx+6,cy+4,p);}
            }
        } else if(kind==CLOCK) {
            fill(p,cream);p.setShadowLayer(3,0,4,0x35472d1a);c.drawCircle(64,62,32,p);
            stroke(p,dark?0xff815337:0xffc49a71,1.6f);
            for(int i=0;i<12;i++){double a=i*Math.PI/6;float dx=(float)Math.sin(a),dy=-(float)Math.cos(a);
                c.drawLine(64+dx*25,62+dy*25,64+dx*29,62+dy*29,p);}
            stroke(p,ink,3);c.drawLine(64,62,48,51,p);c.drawLine(64,62,82,51,p);
            stroke(p,0xffb75d32,1.5f);c.drawLine(64,62,63,83,p);fill(p,0xffb75d32);c.drawCircle(64,62,3.5f,p);
        } else if(kind==INSTALL) {
            stroke(p,0xfffff3e5,5);c.drawLine(64,30,64,73,p);c.drawLine(49,59,64,74,p);c.drawLine(64,74,79,59,p);
            Path tray=new Path();tray.moveTo(36,79);tray.lineTo(36,91);tray.quadTo(36,95,41,95);tray.lineTo(87,95);tray.quadTo(92,95,92,91);tray.lineTo(92,79);c.drawPath(tray,p);
        } else if(kind==PHONE) {
            fill(p,ink);Path phone=new Path();phone.moveTo(43,30);phone.cubicTo(24,41,40,85,79,95);
            phone.quadTo(86,97,94,82);phone.lineTo(77,70);phone.quadTo(74,69,69,78);
            phone.quadTo(52,69,49,53);phone.lineTo(56,45);phone.close();c.drawPath(phone,p);
        } else if(kind==MESSAGES) {
            fill(p,0xffc47447);p.setShadowLayer(3,0,4,0x45472c18);round(c,p,28,34,101,84,18);
            Path tail=new Path();tail.moveTo(40,78);tail.lineTo(37,95);tail.lineTo(59,81);tail.close();c.drawPath(tail,p);
            fill(p,0xfffff5e6);for(int i=0;i<3;i++)c.drawCircle(47+i*17,59,3.5f,p);
        } else if(kind==PHOTOS) {
            fill(p,0xffdfb27e);c.drawCircle(84,40,9,p);
            Path m=new Path();m.moveTo(29,92);m.lineTo(51,57);m.quadTo(55,53,60,60);m.lineTo(81,92);m.close();
            p.setShader(new LinearGradient(35,55,70,95,0xffe5bc89,0xffb77041,Shader.TileMode.CLAMP));c.drawPath(m,p);
            fill(p,0xffbc7749);m.reset();m.moveTo(61,92);m.lineTo(80,70);m.quadTo(84,65,90,73);m.lineTo(104,92);m.close();c.drawPath(m,p);
        } else {
            fill(p,ink);for(int i=0;i<9;i++)c.drawCircle(43+(i%3)*21,41+(i/3)*21,5,p);
        }
        return image;
    }
}
