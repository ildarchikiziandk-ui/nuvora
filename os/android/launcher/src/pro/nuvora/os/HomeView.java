package pro.nuvora.os;

import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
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

/** Event-driven Android home screen. Artwork is cached, not continuously animated. */
final class HomeView extends View {
    static final int PAPER=Color.rgb(244,237,227), INK=Color.rgb(43,37,32), TERRA=Color.rgb(181,86,47);
    private final HomeActivity host;
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG|Paint.FILTER_BITMAP_FLAG);
    private final RectF rect=new RectF();
    private final SoftIcons softIcons=new SoftIcons();
    private final PaperWallpaper wallpaper=new PaperWallpaper();
    private Typeface body,display;
    private Bitmap whale;
    private final LruCache<String,Drawable> icons=new LruCache<String,Drawable>(24);
    private float scale=1,height=960,originX,downX,downY;
    private int paper,ink,card,muted,border,accent;
    private boolean dark;
    int page=0,offset=0;

    HomeView(HomeActivity activity) {
        super(activity);host=activity;setLayerType(View.LAYER_TYPE_HARDWARE,null);
        try{body=Typeface.createFromAsset(activity.getAssets(),"onest.ttf");display=Typeface.createFromAsset(activity.getAssets(),"unbounded.ttf");}
        catch(Exception e){body=Typeface.DEFAULT;display=Typeface.DEFAULT_BOLD;}
        try(java.io.InputStream source=activity.getAssets().open("nuvora.png")){whale=BitmapFactory.decodeStream(source);}catch(Exception ignored){}
        setContentDescription("Главный экран Nuvora. Проведи вверх для списка приложений.");
        setFocusable(true);
    }
    void refreshIcons(){icons.evictAll();}
    private void fill(int color) {
        paint.clearShadowLayer();paint.setShader(null);paint.setColorFilter(null);paint.setAlpha(255);
        paint.setColor(color);paint.setStyle(Paint.Style.FILL);
    }
    private void block(Canvas c,float x,float y,float w,float h,float radius,int color) {
        fill(color);rect.set(x,y,x+w,y+h);c.drawRoundRect(rect,radius,radius,paint);
    }
    private void sheet(Canvas c,float x,float y,float w,float h,float r) {
        block(c,x,y+3,w,h,r,dark?0x25000000:0x175d351d);
        block(c,x,y,w,h,r,dark?0xef332a23:0xe8fff8ed);
        fill(dark?0x40d5ad89:0xc0ffffff);paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(1);
        rect.set(x+1,y+1,x+w-1,y+h-1);c.drawRoundRect(rect,r,r,paint);
        paint.setStyle(Paint.Style.FILL);
    }
    private void txt(Canvas c,String value,float x,float baseline,float size,int color,boolean title) {
        fill(color);paint.setTypeface(title?display:body);paint.setTextSize(size);c.drawText(value,x,baseline,paint);
    }
    private void center(Canvas c,String value,float cx,float baseline,float size,int color) {
        paint.setTypeface(body);paint.setTextSize(size);
        txt(c,value,cx-paint.measureText(value)/2,baseline,size,color,false);
    }
    private void logo(Canvas c,float x,float y,float size,boolean white) {
        if(whale==null)return;
        fill(ink);
        if(white)paint.setColorFilter(new PorterDuffColorFilter(Color.WHITE,PorterDuff.Mode.SRC_IN));
        c.drawBitmap(whale,null,new RectF(x,y,x+size,y+size),paint);paint.setColorFilter(null);
    }
    private void artwork(Canvas c,int kind,float cx,float y,float size) {
        softIcons.draw(c,kind,cx,y,size,dark,paint);
        if(kind==SoftIcons.NUVORA)logo(c,cx-size*.32f,y+size*.18f,size*.64f,true);
    }
    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        if(getWidth()==0||getHeight()==0)return;
        scale=Math.min(getWidth()/480f,getHeight()/960f);height=getHeight()/scale;originX=(getWidth()-480*scale)/2;
        dark=host.dark();paper=dark?0xff1d1916:PAPER;ink=dark?0xfff1e8dc:INK;
        card=dark?0xff302720:0xfffbf7f1;muted=dark?0xffc9b6a1:0xff665344;
        border=dark?0xff504135:0xffe5d2bd;accent=dark?0xffdc9269:TERRA;
        canvas.drawColor(paper);
        // Fill the whole display even when a short screen needs a narrower UI layout.
        canvas.save();canvas.scale(getWidth()/480f,getHeight()/height);
        wallpaper.draw(canvas,height,dark,paint);canvas.restore();
        canvas.save();canvas.translate(originX,0);canvas.scale(scale,scale);
        if(page==0)drawHome(canvas);else if(page==1)drawApps(canvas);else drawSettings(canvas);
        canvas.restore();
    }
    private float gridTop(){return height-482;}
    private void drawHome(Canvas c) {
        logo(c,31,118,30,false);txt(c,"Nuvora",72,146,25,ink,false);
        String time=new SimpleDateFormat("HH:mm",Locale.ROOT).format(new Date());
        txt(c,time,28,245,86,ink,false);
        String date=new SimpleDateFormat("EEEE, d MMMM",new Locale("ru")).format(new Date());
        if(!date.isEmpty())date=date.substring(0,1).toUpperCase(new Locale("ru"))+date.substring(1);
        txt(c,date,33,281,18,muted,false);
        String[] names={"Nuvora","Камера","Файлы","Настройки","Браузер","Калькулятор","Часы","Установить"};
        int[] kinds={SoftIcons.NUVORA,SoftIcons.CAMERA,SoftIcons.FILES,SoftIcons.SETTINGS,
                     SoftIcons.BROWSER,SoftIcons.CALCULATOR,SoftIcons.CLOCK,SoftIcons.INSTALL};
        for(int i=0;i<8;i++) {
            float cx=69+(i%4)*114,y=gridTop()+(i/4)*152;
            artwork(c,kinds[i],cx,y,110);center(c,names[i],cx,y+120,16,ink);
        }
        float dock=height-142;
        sheet(c,18,dock,444,114,38);
        int[] dockKinds={SoftIcons.PHONE,SoftIcons.MESSAGES,SoftIcons.PHOTOS,SoftIcons.APPS};
        for(int i=0;i<4;i++)artwork(c,dockKinds[i],79+i*107,dock+7,101);
    }
    private int appRows(){return Math.max(1,(int)((height-240)/138));}
    private void drawApps(Canvas c) {
        txt(c,"Приложения",28,64,27,ink,true);sheet(c,12,94,456,height-112,32);
        txt(c,"Все установленные приложения",32,134,17,muted,false);
        int visible=appRows()*4;
        if(offset>=host.apps.size())offset=0;
        for(int i=0;i<visible&&offset+i<host.apps.size();i++) {
            ResolveInfo app=host.apps.get(offset+i);float cx=69+(i%4)*114,y=170+(i/4)*138;
            String key=app.activityInfo.packageName+"/"+app.activityInfo.name;
            Drawable icon=icons.get(key);
            if(icon==null){icon=app.loadIcon(host.getPackageManager());icons.put(key,icon);}
            block(c,cx-39,y-5,78,78,25,dark?0xff45372b:0xfff2e2cd);
            icon.setBounds((int)cx-30,(int)y+4,(int)cx+30,(int)y+64);icon.draw(c);
            String label=app.loadLabel(host.getPackageManager()).toString();paint.setTypeface(body);paint.setTextSize(15);
            if(paint.measureText(label)>103){int length=paint.breakText(label,true,90,null);label=label.substring(0,length)+"…";}
            center(c,label,cx,y+101,15,ink);
        }
        if(host.apps.isEmpty())txt(c,"Приложения не найдены",32,210,19,muted,false);
        float footer=height-76;
        txt(c,"Домой",33,footer+23,18,ink,false);
        String range=host.apps.isEmpty()?"0":(offset+1)+"—"+Math.min(host.apps.size(),offset+visible);
        center(c,range,240,footer+23,16,muted);
        txt(c,"Дальше",365,footer+23,18,accent,false);
    }
    private void drawSettings(Canvas c) {
        txt(c,"Настройки",28,64,27,ink,true);sheet(c,12,94,456,height-112,32);
        txt(c,"Nuvora Home",32,135,18,muted,false);
        String[] titles={dark?"Светлая тема":"Тёмная тема","Настройки Android","Установить APK","Скачать приложения"};
        int[] art={SoftIcons.PHOTOS,SoftIcons.SETTINGS,SoftIcons.INSTALL,SoftIcons.BROWSER};
        for(int i=0;i<titles.length;i++) {
            float y=165+i*108;
            block(c,28,y,424,90,25,dark?0x994f3c2c:0xc0fff9f0);
            artwork(c,art[i],65,y+8,72);
            txt(c,titles[i],116,y+53,20,ink,false);txt(c,">",419,y+53,20,accent,false);
        }
        txt(c,"Nuvora Home 0.4",33,650,16,muted,false);
        txt(c,"Домой",33,height-53,18,accent,false);
    }
    private void homeTap(float x,float y) {
        int row=-1;
        for(int r=0;r<2;r++){float top=gridTop()+r*152;if(y>=top&&y<top+128)row=r;}
        int col=(int)((x-12)/114);
        if(row>=0&&x>=12&&x<468&&col>=0&&col<4) {
            int item=row*4+col;
            if(item==0)host.openNuvora();
            else if(item==1)host.quickAction(3);
            else if(item==2)host.open(new Intent("android.intent.action.VIEW_DOWNLOADS"));
            else if(item==3)page=2;
            else if(item==4)host.quickAction(2);
            else if(item==5)host.open(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN,Intent.CATEGORY_APP_CALCULATOR));
            else if(item==6)host.open(new Intent("android.intent.action.SHOW_ALARMS"));
            else host.pickApk();
        } else if(y>=height-142&&y<height-28&&x>=18&&x<462) {
            int item=Math.max(0,Math.min(3,(int)((x-25)/107)));
            if(item==0)host.quickAction(0);else if(item==1)host.quickAction(1);
            else if(item==2)host.open(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN,Intent.CATEGORY_APP_GALLERY));
            else{page=1;offset=0;}
        }
    }
    @Override public boolean onTouchEvent(MotionEvent e) {
        if(scale<=0)return false;
        float x=(e.getX()-originX)/scale,y=e.getY()/scale;
        if(e.getAction()==MotionEvent.ACTION_DOWN){downX=x;downY=y;return true;}
        if(e.getAction()!=MotionEvent.ACTION_UP)return true;
        if(Math.abs(y-downY)>70) {
            if(page==0&&y<downY){page=1;offset=0;}
            else if(page==1){int count=appRows()*4;offset=Math.max(0,offset+(y<downY?count:-count));if(offset>=host.apps.size())offset=0;}
            invalidate();return true;
        }
        if(Math.abs(x-downX)>40)return true;
        performClick();
        if(page==0)homeTap(x,y);
        else if(page==1) {
            int rows=appRows(),visible=rows*4;
            if(y>=height-82){if(x<150)page=0;else if(x>330){offset+=visible;if(offset>=host.apps.size())offset=0;}}
            else if(y>=170&&x>=12&&x<468) {
                int col=Math.min(3,Math.max(0,(int)((x-12)/114))),row=(int)((y-170)/138),i=offset+row*4+col;
                if(row<rows&&i<host.apps.size())host.openApp(host.apps.get(i));
            }
        } else if(y>=height-82)page=0;
        else if(y>=165&&y<579) {
            int item=(int)((y-165)/108);
            if(y>=165+item*108+90)return true;
            if(item==0)host.toggleTheme();else if(item==1)host.open(new Intent(Settings.ACTION_SETTINGS));
            else if(item==2)host.pickApk();
            else host.open(new Intent(Intent.ACTION_VIEW,android.net.Uri.parse("https://f-droid.org")));
        }
        invalidate();return true;
    }
    @Override public boolean performClick(){super.performClick();return true;}
}
