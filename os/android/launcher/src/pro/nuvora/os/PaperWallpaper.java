package pro.nuvora.os;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Shader;

/** Low-resolution, cached paper artwork; bitmap is rebuilt only for size/theme. */
final class PaperWallpaper {
    private Bitmap cache;
    private int cacheHeight;
    private boolean cacheDark;
    void draw(Canvas target,float height,boolean dark,Paint output) {
        int h=Math.max(960,Math.min(1600,Math.round(height)));
        if(cache==null||h!=cacheHeight||dark!=cacheDark) {
            cacheHeight=h;cacheDark=dark;cache=build(h,dark);
        }
        output.setShader(null);output.setColorFilter(null);output.setAlpha(255);
        target.drawBitmap(cache,null,new RectF(0,0,480,height),output);
    }
    private static Bitmap build(int h,boolean dark) {
        Bitmap image=Bitmap.createBitmap(480,h,Bitmap.Config.ARGB_8888);
        Canvas c=new Canvas(image);Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
        c.drawColor(dark?0xff1d1916:HomeView.PAPER);
        Path fold=new Path();fold.moveTo(132,-40);fold.cubicTo(266,70,388,90,379,211);
        fold.cubicTo(368,314,198,332,-30,398);fold.lineTo(520,406);fold.lineTo(520,-40);fold.close();
        p.setColor(dark?0xff302720:0xfff6e8d7);p.setShadowLayer(20,-4,10,dark?0x60000000:0x28623d20);
        p.setShader(new LinearGradient(200,0,406,355,dark?0xff3a2c22:0xfffff9ee,dark?0xff241d18:0xffe8d3b9,Shader.TileMode.CLAMP));c.drawPath(fold,p);
        p.clearShadowLayer();
        fold.reset();fold.moveTo(-40,h*.40f);fold.cubicTo(177,h*.40f,372,h*.29f,520,h*.21f);
        fold.lineTo(520,h*.51f);fold.cubicTo(259,h*.45f,134,h*.48f,-40,h*.60f);fold.close();
        p.setShadowLayer(14,0,-3,dark?0x40000000:0x185f3f24);
        p.setShader(new LinearGradient(0,h*.39f,200,h*.62f,dark?0xff34291f:0xfffff7e9,dark?0xff241d17:0xffead8c1,Shader.TileMode.CLAMP));c.drawPath(fold,p);
        p.clearShadowLayer();
        fold.reset();fold.moveTo(-40,h*.84f);fold.cubicTo(150,h*.86f,290,h*.70f,520,h*.71f);
        fold.lineTo(520,h*.80f);fold.cubicTo(240,h*.78f,129,h*.99f,-40,h*.94f);fold.close();
        p.setShadowLayer(10,0,4,0x285b2c15);
        p.setShader(new LinearGradient(20,h*.78f,400,h*.88f,dark?0xff8d4a2a:0xffdb9569,dark?0xff5d2e1c:0xffb55730,Shader.TileMode.CLAMP));c.drawPath(fold,p);
        return image;
    }
}
