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
    private int paper,ink,card,muted,accent;
    private int safeLeft,safeTop,safeRight,safeBottom;
    void safeInsets(int left,int top,int right,int bottom){safeLeft=left;safeTop=top;safeRight=right;safeBottom=bottom;invalidate();}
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
        block(c,x,y,w,h,r,card);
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
        if(kind==SoftIcons.NUVORA)logo(c,cx-size*.24f,y+size*.26f,size*.48f,true);
    }
    private String cut(String value,float max,float size){
        paint.setTypeface(body);paint.setTextSize(size);if(paint.measureText(value)<=max)return value;
        int count=paint.breakText(value,true,Math.max(0,max-12),null);
        if(count>0&&Character.isHighSurrogate(value.charAt(count-1)))count--;return value.substring(0,count)+"…";
    }
    private void appArt(Canvas c,ResolveInfo app,float cx,float y,float size){
        String key=HomeActivity.key(app);Drawable icon=icons.get(key);if(icon==null){icon=app.loadIcon(host.getPackageManager());icons.put(key,icon);}

        icon.setBounds((int)(cx-size*.30f),(int)(y+size*.12f),(int)(cx+size*.30f),(int)(y+size*.72f));icon.draw(c);
        if(host.state.favorite(key)){fill(accent);c.drawCircle(cx+size*.30f,y+size*.72f,4,paint);}
    }
    @Override protected void onDraw(Canvas canvas){
        super.onDraw(canvas);if(getWidth()==0||getHeight()==0)return;
        float availableWidth=Math.max(1,getWidth()-safeLeft-safeRight),availableHeight=Math.max(1,getHeight()-safeTop-safeBottom);
        scale=Math.min(availableWidth/480f,availableHeight/960f);height=availableHeight/scale;originX=safeLeft+(availableWidth-480*scale)/2;
        dark=host.dark();paper=dark?0xff1d1916:PAPER;ink=dark?0xfff1e8dc:INK;
        card=dark?0xff302720:0xfffbf7f1;muted=dark?0xffc9b6a1:0xff665344;
        accent=dark?0xffdc9269:TERRA;
        canvas.drawColor(paper);
        if(!host.state.wallpaper().equals("plain")){
            canvas.save();canvas.scale(getWidth()/480f,getHeight()/height);wallpaper.draw(canvas,height,dark,paint);
            if(host.state.wallpaper().equals("sand")){fill(dark?0x305e361d:0x36e5bc7a);canvas.drawRect(0,0,480,height,paint);}canvas.restore();
        }
        canvas.save();canvas.translate(originX,safeTop);canvas.scale(scale,scale);
        if(page!=0){fill(ink);paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(2);canvas.drawLine(39,45,29,55,paint);canvas.drawLine(29,55,39,65,paint);paint.setStyle(Paint.Style.FILL);}
        if(page==0)drawHome(canvas);else if(page==1)drawApps(canvas);else if(page==3)drawFolders(canvas);else drawSettings(canvas);
        canvas.restore();
    }
    private int columns(){return host.state.columns();}
    private int homeRows(){return (8+columns()-1)/columns();}
    private float homeSize(){float wanted=Math.min(78*host.state.iconScale(),456f/columns()*.96f),minTop=host.state.widgets()?382:305;
        float fit=(height-210-minTop-20-32*(homeRows()-1))/homeRows();return Math.min(wanted,Math.max(60,fit));}
    private float homeStep(){return homeSize()+32;}
    private float gridTop(){return height-210-(homeRows()-1)*homeStep()-homeSize()-20;}
    private int homeItem(float x,float y){if(x<12||x>=468)return -1;int col=(int)((x-12)/(456f/columns()));
        for(int r=0;r<homeRows();r++){float top=gridTop()+r*homeStep();if(y>=top&&y<top+homeSize()+26){int i=r*columns()+col;return i<8?i:-1;}}return -1;}
    private ResolveInfo favoriteAt(int item){java.util.List<ResolveInfo> favorites=host.homeFavorites();int slot=item-4;return slot>=0&&slot<3&&slot<favorites.size()?favorites.get(slot):null;}
    private void drawHome(Canvas c){
        txt(c,host.time(),30,211,72,ink,false);txt(c,host.clockSuffix(),346,207,14,muted,false);
        String date=new SimpleDateFormat("EEEE, d MMMM",new Locale("ru")).format(new Date());
        if(!date.isEmpty())date=date.substring(0,1).toUpperCase(new Locale("ru"))+date.substring(1);
        txt(c,date,34,250,16,muted,false);
        if(host.state.widgets()){
            sheet(c,28,315,213,46,22);sheet(c,253,315,199,46,22);
            String note=host.state.note().replace('\n',' ');if(note.isEmpty())note="Быстрая заметка";
            txt(c,cut(note,184,15),42,344,15,ink,false);
            int battery=host.battery();center(c,battery>=0?"Заряд "+battery+"%":"Приложений: "+host.allApps.size(),352,344,15,ink);
        }
        String[] names={"Nuvora","Камера","Файлы","Настройки","Браузер","Калькулятор","Часы","Установить"};
        int[] kinds={SoftIcons.NUVORA,SoftIcons.CAMERA,SoftIcons.FILES,SoftIcons.SETTINGS,SoftIcons.BROWSER,SoftIcons.CALCULATOR,SoftIcons.CLOCK,SoftIcons.INSTALL};
        float cell=456f/columns(),size=homeSize();
        for(int i=0;i<8;i++){float cx=12+(i%columns()+.5f)*cell,y=gridTop()+(i/columns())*homeStep();ResolveInfo favorite=favoriteAt(i);
            if(favorite==null)artwork(c,kinds[i],cx,y,size);else appArt(c,favorite,cx,y,size);
            if(host.state.labels()){float text=16*host.state.textScale();center(c,cut(favorite==null?names[i]:host.label(favorite),cell-5,text),cx,y+size+20,text,ink);}
        }
        float dock=height-142;
        int[] dockKinds={SoftIcons.PHONE,SoftIcons.MESSAGES,SoftIcons.PHOTOS,SoftIcons.APPS};for(int i=0;i<4;i++)artwork(c,dockKinds[i],79+i*107,dock+15,76);
    }
    private int appRows(){return Math.max(1,(int)((height-503)/138)+1);}
    private void drawApps(Canvas c){
        txt(c,"Приложения",64,64,26,ink,false);
        block(c,28,113,424,51,24,card);txt(c,cut(host.query.isEmpty()?"Поиск приложений":host.query,370,18),45,146,18,muted,false);
        block(c,28,183,123,42,21,!host.favoritesOnly?accent:card);center(c,"Все",89,210,16,!host.favoritesOnly?paper:ink);
        block(c,163,183,149,42,21,host.favoritesOnly?accent:card);center(c,"Избранное",237,210,16,host.favoritesOnly?paper:ink);
        block(c,324,183,128,42,21,card);center(c,"Папки",388,210,16,ink);
        txt(c,"Сортировка: "+(host.state.sort().equals("recent")?"недавние":host.state.sort().equals("favorites")?"избранное":"А–Я"),32,258,15,muted,false);
        txt(c,"Изменить",371,258,15,accent,false);
        int visible=appRows()*columns();if(offset>=host.apps.size())offset=0;
        float cell=456f/columns();
        for(int i=0;i<visible&&offset+i<host.apps.size();i++){
            ResolveInfo app=host.apps.get(offset+i);float cx=12+(i%columns()+.5f)*cell,y=286+(i/columns())*138;
            float size=Math.min(100*host.state.iconScale(),cell*.95f);appArt(c,app,cx,y,size);
            if(host.state.labels()){float text=15*host.state.textScale();center(c,cut(host.label(app),cell-6,text),cx,y+110,text,ink);}
        }
        if(host.apps.isEmpty())txt(c,"Приложения не найдены",32,320,19,muted,false);
        footer(c,host.apps.isEmpty()?"0":(offset+1)+"—"+Math.min(host.apps.size(),offset+visible));
    }
    private void footer(Canvas c,String middle){center(c,middle,240,height-62,13,muted);}
    private int folderRows(){return Math.max(1,(int)((height-330)/98));}
    private void drawFolders(Canvas c){
        txt(c,"Папки",64,64,26,ink,false);
        block(c,28,114,424,51,23,accent);center(c,"+ Новая папка",240,148,18,paper);
        java.util.List<String> folders=host.state.folders();if(offset>=folders.size())offset=0;
        for(int i=0;i<folderRows()&&offset+i<folders.size();i++){String name=folders.get(offset+i);float y=191+i*98;block(c,28,y,424,84,24,card);artwork(c,SoftIcons.FILES,65,y+6,73);
            txt(c,cut(name,290,21),116,y+37,21,ink,false);txt(c,"Приложений: "+host.state.folderApps(name).size(),116,y+65,14,muted,false);}
        if(folders.isEmpty())txt(c,"Создай папку для своих приложений",31,225,17,muted,false);
        footer(c,folders.isEmpty()?"0":(offset+1)+"—"+Math.min(folders.size(),offset+folderRows()));
    }
    private void drawSettings(Canvas c){
        txt(c,"Настройки",64,64,26,ink,false);txt(c,"Nuvora Home",32,135,18,muted,false);
        String[] titles={"Оформление","Избранное","Папки","Скрытые приложения","Быстрые действия","Копия и сброс","Установить APK","Настройки Android"};
        for(int i=0;i<titles.length;i++){float y=165+i*84;txt(c,titles[i],32,y+43,19,ink,false);txt(c,"›",428,y+43,23,muted,false);
            fill(dark?0xff39332d:0xffe7ded3);c.drawRect(32,y+73,448,y+74,paint);}
        txt(c,"Nuvora Home 0.6",33,868,13,muted,false);
    }

    private boolean homeTap(float x,float y){
        if(host.state.widgets()&&y>=315&&y<361){if(x>=28&&x<241){host.menus.note();return true;}if(x>=253&&x<452){host.menus.quickActions();return true;}}
        int item=homeItem(x,y);
        if(item>=0){ResolveInfo favorite=favoriteAt(item);if(favorite!=null)host.openApp(favorite);
            else if(item==0)host.openNuvora();else if(item==1)host.quickAction(3);else if(item==2)host.open(new Intent("android.intent.action.VIEW_DOWNLOADS"));else if(item==3)page=2;
            else if(item==4)host.quickAction(2);else if(item==5)host.open(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN,Intent.CATEGORY_APP_CALCULATOR));else if(item==6)host.open(new Intent("android.intent.action.SHOW_ALARMS"));else host.pickApk();return true;
        }
        if(y>=height-142&&y<height-28&&x>=18&&x<462){int dock=Math.max(0,Math.min(3,(int)((x-25)/107)));if(dock==0)host.quickAction(0);else if(dock==1)host.quickAction(1);else if(dock==2)host.open(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN,Intent.CATEGORY_APP_GALLERY));else{page=1;offset=0;}return true;}return false;
    }
    private boolean longPress(float x,float y){
        if(page==0){int item=homeItem(x,y);ResolveInfo app=favoriteAt(item);
            if(app!=null)host.menus.appMenu(app);else if(item>=4&&item<=6)host.menus.chooseFavorite();else host.menus.customize();return true;
        }
        if(page==1&&y>=286&&y<height-100&&x>=12&&x<468){int col=(int)((x-12)/(456f/columns())),row=(int)((y-286)/138),index=offset+row*columns()+col;
            if(row<appRows()&&index<host.apps.size()){host.menus.appMenu(host.apps.get(index));return true;}}
        if(page==3&&y>=191&&y<height-100){int row=(int)((y-191)/98),index=offset+row;java.util.List<String> folders=host.state.folders();if(row<folderRows()&&index<folders.size()){host.menus.folderMenu(folders.get(index));return true;}}
        return false;
    }
    private long downTime,lastBlankTap;private boolean held,moved;
    private final Runnable hold=new Runnable(){@Override public void run(){if(!moved){held=longPress(downX,downY);}}};
    @Override public boolean onTouchEvent(MotionEvent e){
        if(scale<=0)return false;float x=(e.getX()-originX)/scale,y=(e.getY()-safeTop)/scale;
        if(e.getAction()==MotionEvent.ACTION_DOWN&&(e.getY()<safeTop||e.getY()>=getHeight()-safeBottom||e.getX()<safeLeft||e.getX()>=getWidth()-safeRight))return false;
        if(e.getAction()==MotionEvent.ACTION_DOWN){downX=x;downY=y;downTime=e.getEventTime();held=false;moved=false;postDelayed(hold,android.view.ViewConfiguration.getLongPressTimeout());return true;}
        if(e.getAction()==MotionEvent.ACTION_MOVE){if(Math.abs(x-downX)>18||Math.abs(y-downY)>18){moved=true;removeCallbacks(hold);}return true;}
        if(e.getAction()==MotionEvent.ACTION_CANCEL){removeCallbacks(hold);return true;}
        if(e.getAction()!=MotionEvent.ACTION_UP)return true;removeCallbacks(hold);
        if(!held&&!moved&&Math.abs(x-downX)<=18&&Math.abs(y-downY)<=18&&e.getEventTime()-downTime>=android.view.ViewConfiguration.getLongPressTimeout())held=longPress(x,y);
        if(held)return true;
        if(Math.abs(y-downY)>70){if(page==0){if(y<downY){page=1;offset=0;}else host.menus.search();}
            else if(y>downY&&downY<286){page=0;offset=0;}
            else if(page==1){int count=appRows()*columns();offset=Math.max(0,offset+(y<downY?count:-count));if(offset>=host.apps.size())offset=0;}
            else if(page==3){int count=folderRows();offset=Math.max(0,offset+(y<downY?count:-count));if(offset>=host.state.folders().size())offset=0;}invalidate();return true;}
        if(Math.abs(x-downX)>70){if(x<downX&&page==0){page=3;offset=0;}else if(x>downX){page=0;offset=0;}invalidate();return true;}
        if(moved||Math.abs(x-downX)>18||Math.abs(y-downY)>18)return true;
        performClick();
        if(page!=0&&x<58&&y<83){page=0;offset=0;invalidate();return true;}
        if(page==0){boolean used=homeTap(x,y);if(!used){if(lastBlankTap>0&&e.getEventTime()-lastBlankTap<android.view.ViewConfiguration.getDoubleTapTimeout()){host.menus.quickActions();lastBlankTap=0;}else lastBlankTap=e.getEventTime();}else lastBlankTap=0;}
        else if(page==1){
            if(y>=height-100)return true;
            else if(y>=113&&y<164)host.menus.search();
            else if(y>=183&&y<225){if(x<151){host.favoritesOnly=false;host.rebuildApps();}else if(x<312){host.favoritesOnly=true;host.rebuildApps();}else{page=3;offset=0;}}
            else if(y>=235&&y<270)host.menus.sorting();
            else if(y>=286&&x>=12&&x<468){int col=(int)((x-12)/(456f/columns())),row=(int)((y-286)/138),index=offset+row*columns()+col;if(row<appRows()&&index<host.apps.size())host.openApp(host.apps.get(index));}
        }else if(page==3){java.util.List<String> folders=host.state.folders();if(y>=height-100)return true;
            else if(y>=114&&y<165)host.menus.createFolder();else if(y>=191){int row=(int)((y-191)/98),index=offset+row;if(row<folderRows()&&index<folders.size())host.menus.folder(folders.get(index));}
        }else if(y>=height-100)return true;
        else if(y>=165&&y<828){int item=(int)((y-165)/84);if(y>=165+item*84+75)return true;
            if(item==0)host.menus.customize();else if(item==1){host.favoritesOnly=true;host.query="";host.rebuildApps();page=1;}else if(item==2){page=3;offset=0;}
            else if(item==3)host.menus.hidden();else if(item==4)host.menus.quickActions();else if(item==5)host.menus.backup();else if(item==6)host.pickApk();else host.open(new Intent(Settings.ACTION_SETTINGS));}
        invalidate();return true;
    }
    @Override public boolean performClick(){super.performClick();return true;}
}
