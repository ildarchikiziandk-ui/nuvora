package pro.nuvora.os;
import android.app.AlertDialog;
import android.content.*;
import android.content.pm.*;
import android.net.Uri;
import android.os.*;
import android.widget.*;
import org.json.*;
import java.io.*;
import java.net.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;

/** First curated store: original upstream APKs, pinned SHA256, explicit system install. */
public class StoreActivity extends AppBase {
    final ExecutorService worker=Executors.newSingleThreadExecutor();volatile HttpURLConnection connection;volatile boolean busy;JSONObject catalog;TextView status;
    @Override public void onCreate(Bundle b){super.onCreate(b);title("Nuvora Store");status=text("Проверенный каталог F-Droid",14);root.addView(status);scroll();try{ByteArrayOutputStream bytes=new ByteArrayOutputStream();try(InputStream in=getAssets().open("store-catalog.json")){byte[] data=new byte[8192];int n;while((n=in.read(data))!=-1){if(bytes.size()+n>262144)throw new IOException();bytes.write(data,0,n);}}catalog=new JSONObject(new String(bytes.toByteArray(),"UTF-8"));render();}catch(Exception e){status.setText("Каталог недоступен в этой сборке");}}
    static String androidVersion(int api){int[] apis={16,17,18,19,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37};String[] versions={"4.1","4.2","4.3","4.4","5.0","5.1","6.0","7.0","7.1","8.0","8.1","9","10","11","12","12L","13","14","15","16","17"};for(int i=0;i<apis.length;i++)if(apis[i]==api)return versions[i];return Integer.toString(api);}
    String[] abis(){return Build.VERSION.SDK_INT>=21?Build.SUPPORTED_ABIS:new String[]{Build.CPU_ABI,Build.CPU_ABI2};}
    void render() throws Exception {body.removeAllViews();JSONArray apps=catalog.getJSONArray("apps");for(int i=0;i<apps.length();i++){final JSONObject app=apps.getJSONObject(i);final JSONObject version=StoreCatalog.choose(app,Build.VERSION.SDK_INT,abis());String installed="";try{PackageInfo p=getPackageManager().getPackageInfo(app.getString("package"),0);installed=p.versionCode>=(version==null?0:version.getLong("versionCode"))?" · установлено":" · доступно обновление";}catch(PackageManager.NameNotFoundException ignored){}
        body.addView(text(app.getString("name")+installed,22));body.addView(text(app.getString("license")+"\n"+(version==null?"Нет подходящей версии в этом каталоге":version.getString("versionName")+" · Android "+androidVersion(version.getInt("minSdkVersion"))+"+ · "+(version.getLong("size")/1048576)+" МБ"),13));
        if(version!=null)add("Скачать и установить",new Action(){public void run(){confirm("Установить "+app.optString("name")+"?","Источник: f-droid.org. Лицензия: "+app.optString("license")+". Будет загружен оригинальный APK; установку подтвердит Android.",new Action(){public void run(){download(app,version);}});}});
        add("Описание, исходники и условия",new Action(){public void run(){open(new Intent(StoreActivity.this,BrowserActivity.class).setData(Uri.parse(app.optString("website"))));}});
    }
    add("Открыть установленный F-Droid",new Action(){public void run(){Intent i=getPackageManager().getLaunchIntentForPackage("org.fdroid.fdroid");if(i==null)message("Сначала установи F-Droid из списка выше");else open(i);}});body.addView(text("Это начальный каталог из 5 приложений, а не зеркало Google Play. Полный поиск и обновления — в F-Droid. Каталог этой версии обновляется вместе с Nuvora Home.\nСнимок репозитория: "+new java.text.SimpleDateFormat("dd.MM.yyyy",Locale.ROOT).format(new Date(catalog.getLong("timestamp"))),12));}
    void download(final JSONObject app,final JSONObject version){if(busy){message("Дождись текущей загрузки");return;}busy=true;status.setText("Загрузка "+app.optString("name")+"… Не закрывай этот экран.");worker.execute(new Runnable(){public void run(){File part=null,target=null;try{String name=version.getString("apkName");if(!name.matches("[A-Za-z0-9_.-]+\\.apk"))throw new IOException("Неверное имя APK");File dir=new File(getCacheDir(),"packages");if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException("Нет папки загрузки");String id=UUID.randomUUID().toString().replace("-","");part=new File(dir,id+".part");target=new File(dir,id+".apk");
        connection=(HttpURLConnection)new URL("https://f-droid.org/repo/"+name).openConnection();connection.setConnectTimeout(20000);connection.setReadTimeout(30000);connection.setInstanceFollowRedirects(false);if(connection.getResponseCode()!=200)throw new IOException("Репозиторий ответил "+connection.getResponseCode());try(InputStream in=connection.getInputStream();FileOutputStream out=new FileOutputStream(part)){StoreCatalog.verifiedCopy(in,out,version.getLong("size"),version.getString("hash"));out.getFD().sync();}
        if(!part.renameTo(target))throw new IOException("Не удалось сохранить APK");
        PackageInfo p=getPackageManager().getPackageArchiveInfo(target.getAbsolutePath(),PackageManager.GET_SIGNATURES);if(p==null||!app.getString("package").equals(p.packageName)||p.versionCode!=version.getLong("versionCode")||p.signatures==null||p.signatures.length!=1||!StoreCatalog.hex(MessageDigest.getInstance("SHA-256").digest(p.signatures[0].toByteArray())).equals(version.getString("signer")))throw new IOException("Подпись или идентификатор APK не совпал");
        final Uri uri=Uri.parse("content://"+ApkProvider.AUTHORITY+"/"+target.getName());runOnUiThread(new Runnable(){public void run(){busy=false;if(isFinishing())return;status.setText("APK проверен. Подтверди установку в Android.");startActivity(new Intent(StoreActivity.this,HomeActivity.class).setAction("pro.nuvora.os.INSTALL_SELECTED").setData(uri));}});
    }catch(final Exception e){if(target!=null)target.delete();runOnUiThread(new Runnable(){public void run(){busy=false;if(!isFinishing())status.setText("Загрузка отменена: "+e.getMessage());}});}finally{if(part!=null)part.delete();if(connection!=null){connection.disconnect();connection=null;}}}});}
    @Override protected void onDestroy(){worker.shutdownNow();if(connection!=null)connection.disconnect();super.onDestroy();}
}
