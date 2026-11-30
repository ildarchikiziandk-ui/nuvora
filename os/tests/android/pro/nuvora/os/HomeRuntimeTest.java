package pro.nuvora.os;

import android.content.Intent;
import android.content.pm.ProviderInfo;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.view.MotionEvent;
import android.view.View;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.lang.reflect.Method;
import org.junit.Test;
import org.junit.Before;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=35,manifest=Config.NONE)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class HomeRuntimeTest {
    @Before public void assets() throws Exception {
        Method add=android.content.res.AssetManager.class.getMethod("addAssetPath",String.class);
        add.invoke(RuntimeEnvironment.getApplication().getAssets(),new File("build/android/resources.apk").getAbsolutePath());
        try(InputStream input=RuntimeEnvironment.getApplication().getAssets().open("onest.ttf")){assertTrue(input.read()!=-1);}
    }
    private HomeActivity activity(){return Robolectric.buildActivity(HomeActivity.class).setup().get();}
    private HomeView view(HomeActivity activity){
        HomeView view=new HomeView(activity);
        view.measure(View.MeasureSpec.makeMeasureSpec(480,View.MeasureSpec.EXACTLY),View.MeasureSpec.makeMeasureSpec(960,View.MeasureSpec.EXACTLY));
        view.layout(0,0,480,960);return view;
    }
    private void tap(HomeView view,float x,float y){
        view.onTouchEvent(MotionEvent.obtain(0,0,MotionEvent.ACTION_DOWN,x,y,0));
        view.onTouchEvent(MotionEvent.obtain(0,1,MotionEvent.ACTION_UP,x,y,0));
    }
    @Test public void realCanvasRendersBrandAndThemes() throws Exception {
        HomeActivity activity=activity();HomeView view=view(activity);
        Bitmap image=Bitmap.createBitmap(480,960,Bitmap.Config.ARGB_8888);
        view.draw(new Canvas(image));assertEquals(HomeView.PAPER,image.getPixel(0,0));
        int tile=image.getPixel(50,560);
        assertTrue(android.graphics.Color.red(tile)>android.graphics.Color.green(tile));
        new File("build/android/screens").mkdirs();
        try(FileOutputStream out=new FileOutputStream("build/android/screens/home-light.png")){assertTrue(image.compress(Bitmap.CompressFormat.PNG,100,out));}
        activity.toggleTheme();view.draw(new Canvas(image));assertEquals(0xff1d1916,image.getPixel(0,0));
        try(FileOutputStream out=new FileOutputStream("build/android/screens/home-dark.png")){assertTrue(image.compress(Bitmap.CompressFormat.PNG,100,out));}
        view.page=2;view.draw(new Canvas(image));
        try(FileOutputStream out=new FileOutputStream("build/android/screens/settings-dark.png")){assertTrue(image.compress(Bitmap.CompressFormat.PNG,100,out));}
    }
    @Test public void apkButtonOpensSystemFilePicker(){
        HomeActivity activity=activity();HomeView view=view(activity);
        Bitmap image=Bitmap.createBitmap(480,960,Bitmap.Config.ARGB_8888);view.draw(new Canvas(image));
        tap(view,411,675);
        org.robolectric.shadows.ShadowActivity.IntentForResult started=Shadows.shadowOf(activity).getNextStartedActivityForResult();
        assertNotNull(started);assertEquals(Intent.ACTION_OPEN_DOCUMENT,started.intent.getAction());
        assertEquals("application/vnd.android.package-archive",started.intent.getType());
    }
    @Test public void installationRequestsUserPermissionFirst() throws Exception {
        HomeActivity activity=activity();
        assertFalse(activity.getPackageManager().canRequestPackageInstalls());
        java.lang.reflect.Field pending=HomeActivity.class.getDeclaredField("pendingApk");pending.setAccessible(true);
        pending.set(activity,Uri.parse("content://"+ApkProvider.AUTHORITY+"/0123456789abcdef0123456789abcdef.apk"));
        Method install=HomeActivity.class.getDeclaredMethod("startInstall");install.setAccessible(true);install.invoke(activity);
        org.robolectric.shadows.ShadowActivity.IntentForResult next=Shadows.shadowOf(activity).getNextStartedActivityForResult();
        assertNotNull(next);
        assertEquals(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,next.intent.getAction());
        assertEquals("package:"+activity.getPackageName(),next.intent.getData().toString());
    }
    @Test public void shortDisplayKeepsInstallerReachable() throws Exception {
        HomeActivity activity=activity();HomeView view=new HomeView(activity);
        view.measure(View.MeasureSpec.makeMeasureSpec(480,View.MeasureSpec.EXACTLY),View.MeasureSpec.makeMeasureSpec(800,View.MeasureSpec.EXACTLY));
        view.layout(0,0,480,800);
        Bitmap small=Bitmap.createBitmap(480,800,Bitmap.Config.ARGB_8888);view.draw(new Canvas(small));
        new File("build/android/screens").mkdirs();
        try(FileOutputStream out=new FileOutputStream("build/android/screens/home-480x800.png")){assertTrue(small.compress(Bitmap.CompressFormat.PNG,100,out));}
        tap(view,382.5f,562.5f);
        org.robolectric.shadows.ShadowActivity.IntentForResult next=Shadows.shadowOf(activity).getNextStartedActivityForResult();
        assertNotNull(next);assertEquals(Intent.ACTION_OPEN_DOCUMENT,next.intent.getAction());
    }
    @Test public void apkProviderRejectsTraversalAndWrite() throws Exception {
        ApkProvider provider=new ApkProvider();ProviderInfo info=new ProviderInfo();info.authority=ApkProvider.AUTHORITY;info.exported=false;info.grantUriPermissions=true;
        provider.attachInfo(RuntimeEnvironment.getApplication(),info);
        File root=new File(RuntimeEnvironment.getApplication().getCacheDir(),"packages");assertTrue(root.isDirectory()||root.mkdirs());
        File apk=new File(root,"0123456789abcdef0123456789abcdef.apk");
        try(FileOutputStream out=new FileOutputStream(apk)){out.write(new byte[]{80,75,3,4});}
        Uri valid=Uri.parse("content://"+ApkProvider.AUTHORITY+"/"+apk.getName());
        try(ParcelFileDescriptor fd=provider.openFile(valid,"r")){assertNotNull(fd);}
        for(String mode:new String[]{"w","rw","wa"})try{provider.openFile(valid,mode);fail("must reject writes");}catch(java.io.FileNotFoundException expected){}
        for(String path:new String[]{"../secret","%2e%2e%2fsecret","foo.apk","../../packages/"+apk.getName()}){
            try{provider.openFile(Uri.parse("content://"+ApkProvider.AUTHORITY+"/"+path),"r");fail("must reject traversal");}catch(java.io.FileNotFoundException expected){}
        }
    }
}
