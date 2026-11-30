package pro.nuvora.os;

import android.app.*;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.webkit.*;
import android.widget.*;
import org.json.*;

/** Single-tab HTTPS browser using the platform's updatable WebView engine. */
public class BrowserActivity extends AppBase {
    WebView web;EditText address;ProgressBar progress;ValueCallback<Uri[]> upload;
    static String safeUrl(String value){String s=value.trim();if(s.length()>4096)throw new IllegalArgumentException("Ссылка слишком длинная");if(!s.contains(":"))s="https://"+s;Uri u=Uri.parse(s);if(!"https".equalsIgnoreCase(u.getScheme())||u.getHost()==null||u.getUserInfo()!=null)throw new IllegalArgumentException("Поддерживаются HTTPS-адреса без пароля в ссылке");return s;}
    @Override public void onCreate(Bundle state){super.onCreate(state);title("Nuvora Browser");address=input("Адрес сайта — https://…");address.setSingleLine(true);address.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_URI);root.addView(address);root.addView(button("Перейти",new Action(){public void run(){navigate(address.getText().toString());}}));
        LinearLayout actions=new LinearLayout(this);String[] labels={"‹","›","↻","☆","Закладки"};for(int i=0;i<labels.length;i++){final int index=i;actions.addView(button(labels[i],new Action(){public void run(){if(index==0){if(web.canGoBack())web.goBack();}else if(index==1){if(web.canGoForward())web.goForward();}else if(index==2)web.reload();else if(index==3)bookmark();else bookmarks();}}),new LinearLayout.LayoutParams(0,dp(48),1));}root.addView(actions);
        progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);progress.setMax(100);root.addView(progress,new LinearLayout.LayoutParams(-1,dp(3)));
        web=new WebView(this);WebSettings settings=web.getSettings();settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);if(Build.VERSION.SDK_INT>=16){settings.setAllowFileAccessFromFileURLs(false);settings.setAllowUniversalAccessFromFileURLs(false);}if(Build.VERSION.SDK_INT>=21){settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);}if(Build.VERSION.SDK_INT>=26)settings.setSafeBrowsingEnabled(true);settings.setUserAgentString(settings.getUserAgentString()+" NuvoraBrowser/0.7");
        web.setWebViewClient(new WebViewClient(){@Override public boolean shouldOverrideUrlLoading(WebView v,String url){try{safeUrl(url);return false;}catch(Exception e){message("Эта схема ссылки заблокирована");return true;}}@Override public void onPageFinished(WebView v,String url){address.setText(url);progress.setProgress(100);}});
        web.setWebChromeClient(Build.VERSION.SDK_INT>=21?new ModernChrome():new WebChromeClient(){@Override public void onProgressChanged(WebView v,int n){progress.setProgress(n);}});
        web.setDownloadListener(new DownloadListener(){public void onDownloadStart(final String url,String ua,String cd,String mime,long length){try{final String safe=safeUrl(url);confirm("Скачать файл?",safe,new Action(){public void run(){download(safe);}});}catch(Exception e){message(e.getMessage());}}});
        root.addView(web,new LinearLayout.LayoutParams(-1,0,1));
        Uri incoming=getIntent().getData();if(state!=null&&web.restoreState(state)!=null)return;if(incoming!=null)navigate(incoming.toString());else web.loadDataWithBaseURL("https://nvra.pro/","<html><meta name='viewport' content='width=device-width'><body style='font-family:sans-serif;padding:28px;color:#493c31;background:#f4ede3'><h2>Nuvora Browser</h2><p>Введи HTTPS-адрес сверху.</p><p><a href='https://nvra.pro'>Открыть Nuvora</a></p><p><a href='https://f-droid.org'>Приложения F-Droid</a></p></body></html>","text/html","UTF-8",null);
    }
    void navigate(String s){try{web.loadUrl(safeUrl(s));}catch(Exception e){message(e.getMessage());}}
    JSONArray saved(){try{return new JSONArray(getSharedPreferences("browser",0).getString("bookmarks","[]"));}catch(Exception e){return new JSONArray();}}
    void bookmark(){try{String url=safeUrl(web.getUrl()==null?"":web.getUrl());JSONArray a=saved();for(int i=0;i<a.length();i++)if(url.equals(a.getJSONObject(i).optString("url"))){message("Уже в закладках");return;}if(a.length()>=200){message("Не больше 200 закладок");return;}a.put(new JSONObject().put("url",url).put("title",web.getTitle()==null?url:web.getTitle()));getSharedPreferences("browser",0).edit().putString("bookmarks",a.toString()).apply();message("Закладка сохранена");}catch(Exception e){message("Сначала открой сайт");}}
    void bookmarks(){final JSONArray a=saved();String[] labels=new String[a.length()];for(int i=0;i<labels.length;i++)labels[i]=a.optJSONObject(i).optString("title");new AlertDialog.Builder(this).setTitle("Закладки").setItems(labels,new DialogInterface.OnClickListener(){public void onClick(DialogInterface d,int w){navigate(a.optJSONObject(w).optString("url"));}}).setNegativeButton("Закрыть",null).setNeutralButton("Очистить данные сайтов",new DialogInterface.OnClickListener(){public void onClick(DialogInterface d,int w){confirm("Очистить данные сайтов?","Будут удалены cookies, локальные данные сайтов, кэш и история. Входы на сайтах завершатся.",new Action(){public void run(){CookieManager.getInstance().removeAllCookie();WebStorage.getInstance().deleteAllData();web.clearCache(true);web.clearHistory();message("Данные сайтов очищены");}});}}).show();}
    void download(String url){try{DownloadManager manager=(DownloadManager)getSystemService(DOWNLOAD_SERVICE);String name=java.util.UUID.randomUUID().toString()+ (url.toLowerCase(java.util.Locale.ROOT).contains(".apk")?".apk":".download");DownloadManager.Request request=new DownloadManager.Request(Uri.parse(url)).setTitle("Nuvora Browser").setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED).setDestinationInExternalFilesDir(this,Environment.DIRECTORY_DOWNLOADS,name);manager.enqueue(request);message("Загрузка начата. Результат — в уведомлении Android.");}catch(Exception e){message("Не удалось начать загрузку");}}
    final class ModernChrome extends WebChromeClient {
        @Override public void onProgressChanged(WebView v,int n){progress.setProgress(n);}
        @Override public boolean onShowFileChooser(WebView v,ValueCallback<Uri[]> callback,FileChooserParams params){if(upload!=null)upload.onReceiveValue(null);upload=callback;Intent pick=new Intent(Intent.ACTION_GET_CONTENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);try{startActivityForResult(pick,71);return true;}catch(Exception e){upload=null;return false;}}
    }
    @Override protected void onActivityResult(int request,int result,Intent data){super.onActivityResult(request,result,data);if(request==71&&upload!=null){upload.onReceiveValue(result==RESULT_OK&&data!=null&&data.getData()!=null?new Uri[]{data.getData()}:null);upload=null;}}
    @Override protected void onSaveInstanceState(Bundle b){web.saveState(b);super.onSaveInstanceState(b);}
    @Override public void onBackPressed(){if(web.canGoBack())web.goBack();else super.onBackPressed();}
    @Override protected void onPause(){web.onPause();super.onPause();}
    @Override protected void onResume(){super.onResume();if(web!=null)web.onResume();}
    @Override protected void onDestroy(){if(upload!=null)upload.onReceiveValue(null);if(web!=null){web.stopLoading();web.destroy();}super.onDestroy();}
}
