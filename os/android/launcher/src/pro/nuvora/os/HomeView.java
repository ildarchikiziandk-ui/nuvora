package pro.nuvora.os;

import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffColorFilter;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.provider.Settings;
import android.util.LruCache;
import android.view.MotionEvent;
import android.view.View;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Draws only when the clock, app list, theme, or user input changes. No render loop. */
final class HomeView extends View {
    static final int PAPER=Color.rgb(244,237,227), INK=Color.rgb(43,37,32), TERRA=Color.rgb(181,86,47);
    private final HomeActivity host;
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG|Paint.FILTER_BITMAP_FLAG);
    private final RectF rect=new RectF();
    private Typeface body,display;
    private Bitmap whale;
    private final LruCache<String,Drawable> icons=new LruCache<String,Drawable>(24);
    private float scale=1, height=800, originX, downX,downY;
    private int paper,ink,card,muted,border,accent;
    int page=0,offset=0;
    HomeView(HomeActivity activity){
        super(activity);host=activity;setLayerType(View.LAYER_TYPE_HARDWARE,null);
        try{body=Typeface.createFromAsset(activity.getAssets(),"onest.ttf");display=Typeface.createFromAsset(activity.getAssets(),"unbounded.ttf");}
        catch(Exception e){body=Typeface.DEFAULT;display=Typeface.DEFAULT_BOLD;}
        try(java.io.InputStream source=activity.getAssets().open("nuvora.png")){whale=BitmapFactory.decodeStream(source);}catch(Exception ignored){}
        setContentDescription("Главный экран Nuvora. Проведи вверх для списка приложений.");
        setFocusable(true);
    }
    void refreshIcons(){icons.evictAll();}
    private void fill(int color){paint.setColor(color);paint.setStyle(Paint.Style.FILL);paint.setColorFilter(null);}
    private void block(Canvas c,float x,float y,float w,float h,float radius,int color){fill(color);rect.set(x,y,x+w,y+h);c.drawRoundRect(rect,radius,radius,paint);}
    private void rule(Canvas c,float x,float y,float w){fill(border);c.drawRect(x,y,x+w,y+1,paint);}
    private void txt(Canvas c,String value,float x,float baseline,float size,int color,boolean title){
        fill(color);paint.setTypeface(title?display:body);paint.setTextSize(size);c.drawText(value,x,baseline,paint);
    }
    private void center(Canvas c,String value,float cx,float baseline,float size,int color){
        paint.setTypeface(body);paint.setTextSize(size);txt(c,value,cx-paint.measureText(value)/2,baseline,size,color,false);
    }
    private void logo(Canvas c,float x,float y,float size,boolean white){
        if(whale==null)return;fill(ink);
        if(white)paint.setColorFilter(new PorterDuffColorFilter(Color.WHITE,PorterDuff.Mode.SRC_IN));
        c.drawBitmap(whale,null,new RectF(x,y,x+size,y+size),paint);paint.setColorFilter(null);
    }
    private void symbol(Canvas c,float x,float y,int kind,int color){
        c.save();c.translate(x,y);fill(color);paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(2.3f);paint.setStrokeCap(Paint.Cap.ROUND);
        if(kind==0){Path p=new Path();p.moveTo(8,4);p.cubicTo(1,7,7,25,25,29);p.lineTo(29,23);p.lineTo(21,18);p.lineTo(18,22);p.cubicTo(11,19,8,14,9,11);p.lineTo(13,8);p.close();c.drawPath(p,paint);}
        else if(kind==1){c.drawRoundRect(new RectF(3,4,29,24),6,6,paint);c.drawLine(8,24,5,30,paint);c.drawLine(5,30,16,24,paint);c.drawLine(10,12,22,12,paint);c.drawLine(10,17,18,17,paint);}
        else if(kind==2){c.drawCircle(16,16,13,paint);c.drawOval(new RectF(10,3,22,29),paint);c.drawLine(3,16,29,16,paint);}
        else if(kind==3){c.drawRoundRect(new RectF(2,8,30,27),5,5,paint);c.drawCircle(16,17,6,paint);c.drawLine(10,8,12,4,paint);c.drawLine(12,4,21,4,paint);c.drawLine(21,4,23,8,paint);}
        else if(kind==4){for(int i=0;i<3;i++){c.drawLine(3,7+i*9,29,7+i*9,paint);fill(card);c.drawCircle(i==1?22:10,7+i*9,3.5f,paint);paint.setColor(color);}}
        else if(kind==5){Path p=new Path();p.moveTo(3,10);p.lineTo(3,28);p.lineTo(29,28);p.lineTo(29,8);p.lineTo(15,8);p.lineTo(11,4);p.lineTo(3,4);p.close();c.drawPath(p,paint);}
        else if(kind==6){c.drawRoundRect(new RectF(5,2,27,30),4,4,paint);c.drawLine(10,10,22,10,paint);for(int i=0;i<6;i++)c.drawPoint(11+(i%2)*10,17+(i/2)*4,paint);}
        else if(kind==7){c.drawCircle(16,16,13,paint);Path p=new Path();p.addArc(new RectF(3,3,29,29),90,180);p.close();paint.setStyle(Paint.Style.FILL);c.drawPath(p,paint);}
        else if(kind==8){for(int i=0;i<4;i++)c.drawRoundRect(new RectF(4+(i%2)*15,4+(i/2)*15,13+(i%2)*15,13+(i/2)*15),2,2,paint);}
        else {c.drawLine(16,3,16,23,paint);c.drawLine(9,16,16,23,paint);c.drawLine(16,23,23,16,paint);c.drawLine(4,25,4,30,paint);c.drawLine(4,30,28,30,paint);c.drawLine(28,30,28,25,paint);}
        paint.setStyle(Paint.Style.FILL);c.restore();
    }
    @Override protected void onDraw(Canvas canvas){
        super.onDraw(canvas);scale=Math.min(getWidth()/480f,getHeight()/800f);height=getHeight()/scale;originX=(getWidth()-480*scale)/2;
        boolean dark=host.dark();paper=dark?0xff1d1916:PAPER;ink=dark?0xfff1e8dc:INK;
        card=dark?0xff26211d:0xfffbf7f1;muted=dark?0xffb9ad9d:0xff5f554a;
        border=dark?0xff3a332d:0xffe6dccd;accent=dark?0xffd98058:TERRA;
        canvas.drawColor(paper);canvas.save();canvas.translate(originX,0);canvas.scale(scale,scale);
        if(page==0)drawHome(canvas);else if(page==1)drawApps(canvas);else drawSettings(canvas);
        canvas.restore();
    }
    private void homeIcon(Canvas c,float cx,float y,String label,int kind,boolean nuvora){
        block(c,cx-35,y,70,70,23,nuvora?accent:card);
        if(nuvora)logo(c,cx-27,y+8,54,true);
        else {
            c.save();c.translate(cx-20,y+15);c.scale(1.25f,1.25f);
            symbol(c,0,0,kind,ink);c.restore();
        }
        center(c,label,cx,y+96,15,ink);
    }
    private void drawHome(Canvas c){
        txt(c,"Nuvora",30,43,20,ink,true);
        fill(accent);c.drawCircle(443,36,4,paint);
        String time=new SimpleDateFormat("HH:mm",Locale.ROOT).format(new Date());
        center(c,time,240,169,96,ink);
        String date=new SimpleDateFormat("EEEE, d MMMM",new Locale("ru")).format(new Date());
        if(!date.isEmpty())date=date.substring(0,1).toUpperCase(new Locale("ru"))+date.substring(1);
        center(c,date,240,209,17,muted);
        // Quiet, static brand artwork; no blur, gradients, or animation work.
        if(whale!=null){
            fill(accent);paint.setColorFilter(new PorterDuffColorFilter(accent,PorterDuff.Mode.SRC_IN));paint.setAlpha(32);
            c.drawBitmap(whale,null,new RectF(149,251,331,433),paint);
            paint.setAlpha(255);paint.setColorFilter(null);
        }
        String[] names={"Nuvora","Камера","Файлы","Настройки","Калькулятор","Браузер","Тема","Установить"};
        int[] symbols={0,3,5,4,6,2,7,9};
        for(int i=0;i<8;i++)homeIcon(c,78+(i%4)*108,414+(i/4)*132,names[i],symbols[i],i==0);
        float dock=Math.max(708,height-87);
        block(c,28,dock,424,68,34,border);block(c,29,dock+1,422,66,33,card);
        symbol(c,79,dock+18,0,ink);symbol(c,224,dock+18,1,ink);
        block(c,348,dock+7,88,54,27,accent);symbol(c,376,dock+18,8,Color.WHITE);
    }
    private void drawApps(Canvas c){
        txt(c,"Приложения",28,68,28,ink,true);txt(c,"Все установленные приложения",28,102,17,muted,false);rule(c,28,128,424);
        int rows=Math.max(1,(int)((height-240)/128));int visible=rows*4;
        if(offset>=host.apps.size())offset=0;
        for(int i=0;i<visible&&offset+i<host.apps.size();i++){
            ResolveInfo app=host.apps.get(offset+i);float cx=80+(i%4)*107,y=167+(i/4)*128;
            String key=app.activityInfo.packageName+"/"+app.activityInfo.name;
            Drawable icon=icons.get(key);if(icon==null){icon=app.loadIcon(host.getPackageManager());icons.put(key,icon);}
            icon.setBounds((int)cx-30,(int)y,(int)cx+30,(int)y+60);icon.draw(c);
            String label=app.loadLabel(host.getPackageManager()).toString();paint.setTypeface(body);paint.setTextSize(14);
            if(paint.measureText(label)>100){int length=paint.breakText(label,true,87,null);label=label.substring(0,length)+"…";}
            center(c,label,cx,y+85,14,ink);
        }
        if(host.apps.isEmpty())txt(c,"Приложения не найдены",28,200,20,muted,false);
        rule(c,28,height-82,424);
        txt(c,"Домой",28,height-36,18,ink,false);
        txt(c,(offset+1)+"—"+Math.min(host.apps.size(),offset+visible),184,height-36,16,muted,false);
        txt(c,"Дальше",357,height-36,18,accent,false);
    }
    private void drawSettings(Canvas c){
        txt(c,"Настройки",28,68,28,ink,true);txt(c,"Nuvora Home",28,102,17,muted,false);
        String[] titles={host.dark()?"Светлая тема":"Тёмная тема","Настройки Android","Установить APK","Скачать приложения"};
        for(int i=0;i<titles.length;i++){
            float y=153+i*94;block(c,28,y,424,78,20,card);txt(c,titles[i],47,y+47,21,ink,false);txt(c,">",419,y+47,21,accent,false);
        }
        txt(c,"Nuvora OS / прототип 0.3",28,600,16,muted,false);
        txt(c,"Это оболочка, а не готовая прошивка.",28,631,16,muted,false);
        txt(c,"Домой",28,height-36,18,accent,false);
    }
    @Override public boolean onTouchEvent(MotionEvent e){
        float x=(e.getX()-originX)/scale,y=e.getY()/scale;
        if(e.getAction()==MotionEvent.ACTION_DOWN){downX=x;downY=y;return true;}
        if(e.getAction()!=MotionEvent.ACTION_UP)return true;
        if(Math.abs(y-downY)>70){
            if(page==0&&y<downY){page=1;offset=0;}
            else if(page==1){int count=Math.max(1,(int)((height-240)/128))*4;offset=Math.max(0,offset+(y<downY?count:-count));if(offset>=host.apps.size())offset=0;}
            invalidate();return true;
        }
        if(Math.abs(x-downX)>40)return true;performClick();
        if(page==0){
            float dock=Math.max(708,height-87);
            int row=y>=414&&y<520?0:y>=546&&y<652?1:-1;
            int col=(int)((x-24)/108);
            if(row>=0&&x>=24&&x<456&&col>=0&&col<4){
                int item=row*4+col;
                if(item==0)host.openNuvora();
                else if(item==1)host.quickAction(3);
                else if(item==2)host.open(new Intent("android.intent.action.VIEW_DOWNLOADS"));
                else if(item==3)page=2;
                else if(item==4)host.open(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN,Intent.CATEGORY_APP_CALCULATOR));
                else if(item==5)host.quickAction(2);
                else if(item==6)host.toggleTheme();
                else host.pickApk();
            }else if(y>=dock&&y<dock+68&&x>=28&&x<452){
                if(x<168)host.quickAction(0);else if(x<328)host.quickAction(1);else{page=1;offset=0;}
            }
        }else if(page==1){
            int rows=Math.max(1,(int)((height-240)/128)),visible=rows*4;
            if(y>=height-82){if(x<150){page=0;}else if(x>330){offset+=visible;if(offset>=host.apps.size())offset=0;}}
            else if(y>=167){int col=Math.min(3,Math.max(0,(int)((x-26)/107))),row=(int)((y-167)/128),i=offset+row*4+col;
                if(row<rows&&i<host.apps.size())host.openApp(host.apps.get(i));}
        }else{
            if(y>=height-82)page=0;
            else if(y>=153&&y<529){int item=(int)((y-153)/94);
                if(item==0)host.toggleTheme();else if(item==1)host.open(new Intent(Settings.ACTION_SETTINGS));else if(item==2)host.pickApk();else host.open(new Intent(Intent.ACTION_VIEW,android.net.Uri.parse("https://f-droid.org")));}
        }
        invalidate();return true;
    }
    @Override public boolean performClick(){super.performClick();return true;}
}
