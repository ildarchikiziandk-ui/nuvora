package pro.nuvora.os;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.Intent;
import android.content.DialogInterface;
import android.content.pm.PackageInfo;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.provider.Settings;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

@SuppressWarnings("deprecation")
public final class HomeActivity extends Activity {
    static final String NUVORA = "ru.nvra.app";
    private static final int PICK_APK=41, ALLOW_SOURCE=42, INSTALL_APK=43;
    final ArrayList<ResolveInfo> apps = new ArrayList<ResolveInfo>();
    private HomeView home;
    private final Handler handler = new Handler();
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private Uri pendingApk;
    private boolean copying;
    private final Runnable clock = new Runnable() {
        @Override public void run() {
            if(home!=null)home.invalidate();
            handler.postDelayed(this,60000-System.currentTimeMillis()%60000);
        }
    };
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (state!=null) { String uri=state.getString("pendingApk");if(uri!=null)pendingApk=Uri.parse(uri); }
        applySystemBars();
        home=new HomeView(this);setContentView(home);
    }
    @Override protected void onSaveInstanceState(Bundle out) {
        if(pendingApk!=null)out.putString("pendingApk",pendingApk.toString());
        super.onSaveInstanceState(out);
    }
    @Override protected void onResume() {
        super.onResume();reloadApps();handler.removeCallbacks(clock);handler.post(clock);
    }
    @Override protected void onPause(){handler.removeCallbacks(clock);super.onPause();}
    @Override protected void onDestroy(){worker.shutdown();handler.removeCallbacksAndMessages(null);super.onDestroy();}
    @Override public void onBackPressed(){if(home!=null&&home.page!=0){home.page=0;home.offset=0;home.invalidate();}else super.onBackPressed();}
    void reloadApps(){
        Intent main=new Intent(Intent.ACTION_MAIN);main.addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> found=getPackageManager().queryIntentActivities(main,0);
        apps.clear();
        for(ResolveInfo info:found)if(!getPackageName().equals(info.activityInfo.packageName))apps.add(info);
        Collections.sort(apps,new Comparator<ResolveInfo>(){
            @Override public int compare(ResolveInfo a,ResolveInfo b){
                return a.loadLabel(getPackageManager()).toString().compareToIgnoreCase(b.loadLabel(getPackageManager()).toString());
            }
        });
        if(home!=null){home.refreshIcons();home.invalidate();}
    }
    boolean dark(){return getPreferences(0).getBoolean("dark",false);}
    void toggleTheme(){getPreferences(0).edit().putBoolean("dark",!dark()).apply();applySystemBars();home.invalidate();}
    private void applySystemBars(){
        setTheme(dark()?R.style.Theme_NuvoraHome_Dark:R.style.Theme_NuvoraHome);
        int paper=dark()?0xff1d1916:HomeView.PAPER;
        if(Build.VERSION.SDK_INT>=21){getWindow().setStatusBarColor(paper);getWindow().setNavigationBarColor(paper);}
        if(Build.VERSION.SDK_INT>=23){
            int flags=dark()?0:android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            if(Build.VERSION.SDK_INT>=26&&!dark())flags|=android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            getWindow().getDecorView().setSystemUiVisibility(flags);
        }
    }
    void message(String value){Toast.makeText(this,value,Toast.LENGTH_LONG).show();}
    void openApp(ResolveInfo info){
        Intent intent=new Intent(Intent.ACTION_MAIN);intent.addCategory(Intent.CATEGORY_LAUNCHER);
        intent.setClassName(info.activityInfo.packageName,info.activityInfo.name);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);open(intent);
    }
    void openNuvora(){
        Intent intent=getPackageManager().getLaunchIntentForPackage(NUVORA);
        if(intent!=null)open(intent);else message("В тестовом окружении Nuvora не установлена. В сборку ОС она включена отдельно.");
    }
    void open(Intent intent){try{startActivity(intent);}catch(Exception e){message("Подходящее приложение не установлено");}}
    void quickAction(int item){
        if(item==0)open(new Intent(Intent.ACTION_DIAL,Uri.parse("tel:")));
        else if(item==1)open(new Intent(Intent.ACTION_SENDTO,Uri.parse("smsto:")));
        else if(item==2)open(new Intent(Intent.ACTION_VIEW,Uri.parse("https://nvra.pro")));
        else open(new Intent("android.media.action.STILL_IMAGE_CAMERA"));
    }
    void pickApk(){
        if(copying){message("Подготовка файла ещё идёт");return;}
        Intent pick=new Intent(Build.VERSION.SDK_INT>=19?Intent.ACTION_OPEN_DOCUMENT:Intent.ACTION_GET_CONTENT);
        pick.setType("application/vnd.android.package-archive");pick.addCategory(Intent.CATEGORY_OPENABLE);
        try{startActivityForResult(pick,PICK_APK);}catch(Exception e){message("На устройстве нет приложения для выбора файлов");}
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request==ALLOW_SOURCE){
            if(Build.VERSION.SDK_INT<26||getPackageManager().canRequestPackageInstalls())startInstall();
            else message("Разрешение на установку не выдано");
        }else if(request==PICK_APK&&result==RESULT_OK&&data!=null&&data.getData()!=null)copyApk(data.getData());
        else if(request==INSTALL_APK){pendingApk=null;reloadApps();}
    }
    private void copyApk(final Uri source){
        copying=true;message("Подготавливаю APK…");
        worker.execute(new Runnable(){@Override public void run(){
            File target=null;
            try{
                File dir=new File(getCacheDir(),"packages");if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("Нет папки для установки");
                // Old installation requests expire after 24h; never remove an active request.
                File[] old=dir.listFiles();if(old!=null)for(File f:old)if(f.lastModified()<System.currentTimeMillis()-86400000L)f.delete();
                target=new File(dir,UUID.randomUUID().toString().replace("-","")+".apk");
                InputStream input=getContentResolver().openInputStream(source);
                if(input==null)throw new IOException("Файл недоступен");
                try(InputStream in=input;FileOutputStream out=new FileOutputStream(target)){
                    byte[] buffer=new byte[65536];long total=0;int count;
                    while((count=in.read(buffer))!=-1){total+=count;if(total>1024L*1024*1024)throw new IOException("APK больше 1 ГБ");out.write(buffer,0,count);}
                    out.getFD().sync();
                }
                PackageInfo info=getPackageManager().getPackageArchiveInfo(target.getAbsolutePath(),0);
                if(info==null)throw new IOException("Этот файл не является поддерживаемым APK");
                final Uri uri=Uri.parse("content://"+ApkProvider.AUTHORITY+"/"+target.getName());
                final String packageName=info.packageName;
                handler.post(new Runnable(){@Override public void run(){
                    copying=false;if(isFinishing())return;pendingApk=uri;
                    new AlertDialog.Builder(HomeActivity.this).setTitle("Установить приложение?")
                      .setMessage(packageName+"\nДалее откроется системный установщик Android.")
                      .setNegativeButton("Отмена",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface dialog,int which){pendingApk=null;}})
                      .setPositiveButton("Продолжить",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface dialog,int which){startInstall();}}).show();
                }});
            }catch(final Exception e){
                if(target!=null)target.delete();
                handler.post(new Runnable(){@Override public void run(){copying=false;if(!isFinishing())message("Не удалось подготовить APK: "+e.getMessage());}});
            }
        }});
    }
    private void startInstall(){
        if(pendingApk==null)return;
        if(Build.VERSION.SDK_INT>=26&&!getPackageManager().canRequestPackageInstalls()){
            try{startActivityForResult(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+getPackageName())),ALLOW_SOURCE);}
            catch(Exception e){message("Открой разрешение установки для Nuvora Home в настройках Android");}return;
        }
        Intent intent=new Intent(Intent.ACTION_INSTALL_PACKAGE);
        intent.setDataAndType(pendingApk,"application/vnd.android.package-archive");
        intent.setClipData(ClipData.newRawUri("APK",pendingApk));
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        intent.putExtra(Intent.EXTRA_RETURN_RESULT,true);
        try{startActivityForResult(intent,INSTALL_APK);}catch(Exception e){message("Системный установщик недоступен");}
    }
}
