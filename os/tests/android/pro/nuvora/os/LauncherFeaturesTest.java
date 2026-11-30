package pro.nuvora.os;

import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.MotionEvent;
import android.view.View;
import java.io.File;
import java.io.FileOutputStream;
import java.util.Arrays;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.shadows.ShadowAlertDialog;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=35,manifest=Config.NONE)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class LauncherFeaturesTest {
    private static final String A="org.example.alpha/org.example.alpha.Main", B="org.example.beta/org.example.beta.Main";
    @Before public void assets() throws Exception {
        android.content.res.AssetManager.class.getMethod("addAssetPath",String.class).invoke(RuntimeEnvironment.getApplication().getAssets(),new File("build/android/resources.apk").getAbsolutePath());
    }
    private LauncherState state(){return new LauncherState(RuntimeEnvironment.getApplication().getSharedPreferences("feature-test",Context.MODE_PRIVATE));}
    private ResolveInfo app(String pkg,String label){ResolveInfo info=new ResolveInfo();info.activityInfo=new ActivityInfo();info.activityInfo.packageName=pkg;info.activityInfo.name=pkg+".Main";info.nonLocalizedLabel=label;return info;}
    private HomeActivity host(){HomeActivity a=Robolectric.buildActivity(HomeActivity.class).setup().get();a.allApps.clear();a.allApps.add(app("org.example.alpha","Ёлка"));a.allApps.add(app("org.example.beta","Браузер"));a.rebuildApps();return a;}
    private HomeView view(HomeActivity host){HomeView v=new HomeView(host);v.measure(View.MeasureSpec.makeMeasureSpec(480,View.MeasureSpec.EXACTLY),View.MeasureSpec.makeMeasureSpec(800,View.MeasureSpec.EXACTLY));v.layout(0,0,480,800);v.draw(new Canvas(Bitmap.createBitmap(480,800,Bitmap.Config.ARGB_8888)));return v;}
    @Test public void preferencesPersistAndCanonicalize() throws Exception {
        LauncherState s=state();s.set("columns",5);s.set("note","Найти телефон LG");s.toggleFavorite("org.example.alpha/.Main");
        LauncherState next=state();assertEquals(5,next.columns());assertEquals("Найти телефон LG",next.note());assertEquals(Arrays.asList(A),next.favorites());
        String before=next.exportJson();try{next.set("columns",8);fail();}catch(IllegalArgumentException expected){}assertEquals(before,next.exportJson());
    }
    @Test public void importIsAtomicAndResetCanBeUndone() throws Exception {
        LauncherState s=state();s.set("note","Важная заметка");s.toggleFavorite(A);String before=s.exportJson();
        for(String value:new String[]{"{}","{\"version\":7}","{\"version\":1,\"columns\":3.5}","{\"version\":1,\"hidden\":[\"bad\"]}","{\"version\":1,\"labels\":\"yes\"}"}){
            try{s.importJson(value);fail(value);}catch(org.json.JSONException expected){}assertEquals(before,s.exportJson());
        }
        s.importJson("{\"version\":1,\"theme\":\"dark\"}");assertEquals("dark",s.theme());assertTrue(s.undo());assertEquals(before,s.exportJson());assertFalse(s.undo());
        s.reset();assertEquals("",s.note());assertTrue(s.undo());assertEquals(before,s.exportJson());
    }
    @Test public void foldersValidateBeforeSaving() throws Exception {
        LauncherState s=state();s.createFolder("Учёба");s.folderApp("Учёба",A,true);s.folderApp("Учёба",A,true);assertEquals(1,s.folderApps("Учёба").size());
        String before=s.exportJson();try{s.createFolder("учеба");fail();}catch(IllegalArgumentException expected){}assertEquals(before,s.exportJson());
        try{s.replaceFolderApps("Учёба",Arrays.asList(B,"bad"));fail();}catch(IllegalArgumentException expected){}assertEquals(before,s.exportJson());
        s.renameFolder("Учёба","Школа");assertEquals(Arrays.asList(A),s.folderApps("Школа"));s.deleteFolder("Школа");assertTrue(s.folders().isEmpty());
    }
    @Test public void searchFavoritesHiddenAndRecentCompose(){
        HomeActivity a=host();a.query="елка";a.rebuildApps();assertEquals(1,a.apps.size());assertEquals(A,HomeActivity.key(a.apps.get(0)));
        a.query="";a.state.toggleFavorite(A);a.favoritesOnly=true;a.rebuildApps();assertEquals(1,a.apps.size());
        a.state.hide(A,true);a.rebuildApps();assertTrue(a.apps.isEmpty());assertNull(a.findApp(A,false));assertNotNull(a.findApp(A,true));
        a.favoritesOnly=false;a.state.hide(A,false);a.state.set("sort","recent");a.state.launched(A);a.rebuildApps();assertEquals(A,HomeActivity.key(a.apps.get(0)));
        assertEquals(A,HomeActivity.key(a.homeFavorites().get(0)));
    }
    @Test public void menusUseAndroidPickerAndUninstallConfirmation(){
        HomeActivity a=host();a.menus.backup();AlertDialog dialog=ShadowAlertDialog.getLatestAlertDialog();dialog.getListView().performItemClick(null,0,0);
        org.robolectric.shadows.ShadowActivity.IntentForResult request=Shadows.shadowOf(a).getNextStartedActivityForResult();assertEquals(LauncherMenus.EXPORT,request.requestCode);assertEquals(Intent.ACTION_CREATE_DOCUMENT,request.intent.getAction());assertEquals("application/json",request.intent.getType());
        a.menus.appMenu(a.allApps.get(0));dialog=ShadowAlertDialog.getLatestAlertDialog();dialog.getListView().performItemClick(null,7,7);
        Intent uninstall=Shadows.shadowOf(a).getNextStartedActivity();assertEquals(Intent.ACTION_DELETE,uninstall.getAction());assertEquals("package:org.example.alpha",uninstall.getDataString());
    }
    @Test public void longPressAndSwipeHaveDifferentActions(){
        HomeActivity a=host();HomeView v=view(a);v.page=1;
        v.onTouchEvent(MotionEvent.obtain(0,0,MotionEvent.ACTION_DOWN,70,260,0));v.onTouchEvent(MotionEvent.obtain(0,600,MotionEvent.ACTION_UP,70,260,0));
        assertNotNull(ShadowAlertDialog.getLatestAlertDialog());
        v.page=0;v.onTouchEvent(MotionEvent.obtain(1000,1000,MotionEvent.ACTION_DOWN,240,500,0));v.onTouchEvent(MotionEvent.obtain(1000,1700,MotionEvent.ACTION_UP,240,250,0));assertEquals(1,v.page);
    }
    @Test public void allGridOptionsKeepInstallerOnSmallScreen() throws Exception {
        HomeActivity a=host();HomeView v=view(a);Bitmap image=Bitmap.createBitmap(480,800,Bitmap.Config.ARGB_8888);new File("build/android/screens").mkdirs();
        for(int cols=3;cols<=5;cols++){a.state.set("columns",cols);a.state.set("iconScale",1.15);a.state.set("textScale",1.2);v.page=0;v.draw(new Canvas(image));
            java.lang.reflect.Method top=HomeView.class.getDeclaredMethod("gridTop");top.setAccessible(true);java.lang.reflect.Method step=HomeView.class.getDeclaredMethod("homeStep");step.setAccessible(true);
            float x=(12+(7%cols+.5f)*456/cols)*800/960f+40;float y=((Float)top.invoke(v)+(7/cols)*(Float)step.invoke(v)+20)*800/960f;
            v.onTouchEvent(MotionEvent.obtain(0,0,MotionEvent.ACTION_DOWN,x,y,0));v.onTouchEvent(MotionEvent.obtain(0,1,MotionEvent.ACTION_UP,x,y,0));
            assertEquals("pro.nuvora.os.apps.Store",Shadows.shadowOf(a).getNextStartedActivity().getComponent().getClassName());
        }
        a.state.set("columns",4);a.state.set("iconScale",1);a.state.set("textScale",1);a.state.createFolder("Учёба");a.state.createFolder("Инструменты");a.state.createFolder("Общение");a.state.set("note","Продолжить работу над Nuvora");v.page=3;v.draw(new Canvas(image));
        try(FileOutputStream out=new FileOutputStream("build/android/screens/folders.png")){assertTrue(image.compress(Bitmap.CompressFormat.PNG,100,out));}
    }
    @Test public void systemHomeIntentAndBackReturnToHome(){
        HomeActivity a=host();a.home.page=2;a.onNewIntent(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME));assertEquals(0,a.home.page);
        a.home.page=3;a.onBackPressed();assertEquals(0,a.home.page);
    }
    @Test public void mandatoryBottomInsetIsReservedForAndroid(){
        HomeActivity a=host();HomeView v=view(a);GestureInsets.attach(v);
        android.view.WindowInsets insets=new android.view.WindowInsets.Builder().setInsets(android.view.WindowInsets.Type.systemBars(),android.graphics.Insets.of(0,24,0,32))
            .setMandatorySystemGestureInsets(android.graphics.Insets.of(0,0,0,32)).build();
        v.dispatchApplyWindowInsets(insets);v.draw(new Canvas(Bitmap.createBitmap(480,800,Bitmap.Config.ARGB_8888)));
        assertFalse(v.onTouchEvent(MotionEvent.obtain(0,0,MotionEvent.ACTION_DOWN,240,790,0)));
        assertTrue(v.onTouchEvent(MotionEvent.obtain(0,0,MotionEvent.ACTION_DOWN,240,700,0)));
        v.onTouchEvent(MotionEvent.obtain(0,1,MotionEvent.ACTION_CANCEL,240,700,0));
    }
    @Test public void cancelledSwipeDoesNotLaunchAnApp(){
        HomeActivity a=host();HomeView v=view(a);
        v.onTouchEvent(MotionEvent.obtain(0,0,MotionEvent.ACTION_DOWN,70,470,0));
        v.onTouchEvent(MotionEvent.obtain(0,10,MotionEvent.ACTION_MOVE,100,470,0));
        v.onTouchEvent(MotionEvent.obtain(0,11,MotionEvent.ACTION_UP,100,470,0));
        assertNull(Shadows.shadowOf(a).getNextStartedActivity());
        v.page=1;v.onTouchEvent(MotionEvent.obtain(100,100,MotionEvent.ACTION_DOWN,240,150,0));
        v.onTouchEvent(MotionEvent.obtain(100,120,MotionEvent.ACTION_UP,240,300,0));assertEquals(0,v.page);
    }
    @Test public void minimalMigrationPreservesFavoritesAndFolders(){
        android.content.SharedPreferences prefs=RuntimeEnvironment.getApplication().getSharedPreferences("migration",0);
        prefs.edit().putString("layout","{\"version\":1,\"wallpaper\":\"paper\",\"widgets\":true,\"favorites\":[\"org.example.alpha/.Main\"],\"folders\":[{\"name\":\"Учёба\",\"apps\":[]}]}").apply();
        LauncherState s=new LauncherState(prefs);assertEquals("plain",s.wallpaper());assertFalse(s.widgets());assertEquals(Arrays.asList(A),s.favorites());assertEquals(Arrays.asList("Учёба"),s.folders());
        s.set("wallpaper","paper");s.set("widgets",true);LauncherState next=new LauncherState(prefs);assertEquals("paper",next.wallpaper());assertTrue(next.widgets());
    }

}
