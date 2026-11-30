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
    HomeView home;
    LauncherState state;
    LauncherMenus menus;
    final ArrayList<ResolveInfo> allApps=new ArrayList<ResolveInfo>();
    private final java.util.HashMap<String,String> labels=new java.util.HashMap<String,String>();
    String query="";
    boolean favoritesOnly;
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
        this.state=new LauncherState(getSharedPreferences("launcher",0));
        menus=new LauncherMenus(this);
        applySystemBars();
        home=new HomeView(this);setContentView(home);
        if(Build.VERSION.SDK_INT>=30)GestureInsets.attach(home);
        receiveInstall(getIntent());
    }
    void receiveInstall(Intent intent){if(copying){message("Подготовка APK ещё идёт");return;}if(intent!=null&&"pro.nuvora.os.INSTALL_SELECTED".equals(intent.getAction())&&intent.getData()!=null&&"content".equals(intent.getData().getScheme()))copyApk(intent.getData());}
    @Override protected void onNewIntent(Intent intent){
        super.onNewIntent(intent);setIntent(intent);receiveInstall(intent);
        if(intent.hasCategory(Intent.CATEGORY_HOME)&&home!=null){home.page=0;home.offset=0;home.invalidate();}
    }
    @Override protected void onSaveInstanceState(Bundle out) {
        if(pendingApk!=null)out.putString("pendingApk",pendingApk.toString());
        super.onSaveInstanceState(out);
    }
    @Override protected void onResume() {
        super.onResume();reloadApps();handler.removeCallbacks(clock);handler.post(clock);
    }
    @Override public void onConfigurationChanged(android.content.res.Configuration config){super.onConfigurationChanged(config);refreshTheme();}
    @Override protected void onPause(){handler.removeCallbacks(clock);super.onPause();}
    @Override protected void onDestroy(){worker.shutdown();handler.removeCallbacksAndMessages(null);super.onDestroy();}
    @Override public void onBackPressed(){if(home!=null&&home.page!=0){home.page=0;home.offset=0;home.invalidate();}else super.onBackPressed();}
    static String key(ResolveInfo info){return new android.content.ComponentName(info.activityInfo.packageName,info.activityInfo.name).flattenToString();}
    String label(ResolveInfo info){String result=labels.get(key(info));return result!=null?result:info.loadLabel(getPackageManager()).toString();}
    ResolveInfo findApp(String key,boolean includeHidden){for(ResolveInfo info:allApps)if(key(info).equals(key)&&(includeHidden||!state.hidden(key)))return info;return null;}
    java.util.List<ResolveInfo> homeFavorites(){ArrayList<ResolveInfo> result=new ArrayList<ResolveInfo>();for(String key:state.favorites()){ResolveInfo app=findApp(key,false);if(app!=null&&!NUVORA.equals(app.activityInfo.packageName)){result.add(app);if(result.size()==3)break;}}return result;}
    void reloadApps(){
        Intent main=new Intent(Intent.ACTION_MAIN);main.addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> found=getPackageManager().queryIntentActivities(main,0);
        allApps.clear();labels.clear();
        for(ResolveInfo info:found)if(!HomeActivity.class.getName().equals(info.activityInfo.name)){allApps.add(info);labels.put(key(info),info.loadLabel(getPackageManager()).toString());}
        Collections.sort(allApps,new Comparator<ResolveInfo>(){@Override public int compare(ResolveInfo a,ResolveInfo b){return LauncherState.normalized(label(a)).compareTo(LauncherState.normalized(label(b)));}});
        rebuildApps();if(home!=null)home.refreshIcons();
    }
    void rebuildApps(){
        apps.clear();final String needle=LauncherState.normalized(query);
        for(ResolveInfo info:allApps){String key=key(info);if(state.hidden(key)||(favoritesOnly&&!state.favorite(key)))continue;
            if(!needle.isEmpty()&&!LauncherState.normalized(label(info)+" "+info.activityInfo.packageName).contains(needle))continue;apps.add(info);}
        Collections.sort(apps,new Comparator<ResolveInfo>(){@Override public int compare(ResolveInfo a,ResolveInfo b){
            String ka=key(a),kb=key(b);if(state.sort().equals("recent")){long ta=state.lastLaunch(ka),tb=state.lastLaunch(kb);if(ta!=tb)return ta>tb?-1:1;}
            if(state.sort().equals("favorites")){boolean fa=state.favorite(ka),fb=state.favorite(kb);if(fa!=fb)return fa?-1:1;}
            return LauncherState.normalized(label(a)).compareTo(LauncherState.normalized(label(b)));}});
        if(home!=null){home.offset=0;home.invalidate();}
    }
    boolean dark(){return state!=null&&(state.theme().equals("dark")||(state.theme().equals("system")&&(getResources().getConfiguration().uiMode&android.content.res.Configuration.UI_MODE_NIGHT_MASK)==android.content.res.Configuration.UI_MODE_NIGHT_YES));}
    void toggleTheme(){state.set("theme",dark()?"light":"dark");refreshTheme();}
    void refreshTheme(){applySystemBars();if(home!=null)home.invalidate();}
    void task(Runnable task){worker.execute(task);}
    int battery(){try{Intent battery=registerReceiver(null,new android.content.IntentFilter(Intent.ACTION_BATTERY_CHANGED));if(battery==null)return -1;int level=battery.getIntExtra("level",-1),scale=battery.getIntExtra("scale",-1);return level>=0&&scale>0?Math.min(100,level*100/scale):-1;}catch(Exception e){return -1;}}
    String time(){boolean twelve=state.clock().equals("12")||(state.clock().equals("system")&&!android.text.format.DateFormat.is24HourFormat(this));return new java.text.SimpleDateFormat(twelve?"h:mm":"HH:mm",java.util.Locale.ROOT).format(new java.util.Date());}
    String clockSuffix(){boolean twelve=state.clock().equals("12")||(state.clock().equals("system")&&!android.text.format.DateFormat.is24HourFormat(this));return twelve?new java.text.SimpleDateFormat("a",java.util.Locale.ROOT).format(new java.util.Date()):"";}
    private void applySystemBars(){
        setTheme(dark()?R.style.Theme_NuvoraHome_Dark:R.style.Theme_NuvoraHome);
        int paper=dark()?0xff1d1916:HomeView.PAPER;
        if(Build.VERSION.SDK_INT>=21){getWindow().setStatusBarColor(paper);getWindow().setNavigationBarColor(paper);}
        if(Build.VERSION.SDK_INT>=23){
            int flags=dark()?0:android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            if(Build.VERSION.SDK_INT>=26&&!dark())flags|=android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            getWindow().getDecorView().setSystemUiVisibility(flags);
        }
        if(Build.VERSION.SDK_INT>=30)GestureInsets.window(getWindow());
    }
    void message(String value){Toast.makeText(this,value,Toast.LENGTH_LONG).show();}
    void openApp(ResolveInfo info){
        Intent intent=new Intent(Intent.ACTION_MAIN);intent.addCategory(Intent.CATEGORY_LAUNCHER);
        intent.setClassName(info.activityInfo.packageName,info.activityInfo.name);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);if(open(intent))state.launched(key(info));
    }
    void openNuvora(){
        Intent intent=getPackageManager().getLaunchIntentForPackage(NUVORA);
        if(intent!=null){if(open(intent)&&intent.getComponent()!=null)state.launched(intent.getComponent().flattenToString());}else message("В тестовом окружении Nuvora не установлена. В сборку ОС она включена отдельно.");
    }
    boolean open(Intent intent){try{startActivity(intent);return true;}catch(Exception e){message("Подходящее приложение не установлено");return false;}}
    void quickAction(int item){
        if(item==0)AppBase.launch(this,"Phone");
        else if(item==1)open(new Intent(Intent.ACTION_SENDTO,Uri.parse("smsto:")));
        else if(item==2)AppBase.launch(this,"Browser");
        else AppBase.launch(this,"Camera");
    }
    void pickApk(){
        if(copying){message("Подготовка файла ещё идёт");return;}
        Intent pick=new Intent(Build.VERSION.SDK_INT>=19?Intent.ACTION_OPEN_DOCUMENT:Intent.ACTION_GET_CONTENT);
        pick.setType("application/vnd.android.package-archive");pick.addCategory(Intent.CATEGORY_OPENABLE);
        try{startActivityForResult(pick,PICK_APK);}catch(Exception e){message("На устройстве нет приложения для выбора файлов");}
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if((request==LauncherMenus.EXPORT||request==LauncherMenus.IMPORT)&&result==RESULT_OK&&data!=null&&data.getData()!=null){menus.fileResult(request,data.getData());return;}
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
