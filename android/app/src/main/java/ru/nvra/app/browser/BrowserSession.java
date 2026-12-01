package ru.nvra.app.browser;
import ru.nvra.app.R;
import android.os.Bundle;
import android.webkit.WebView;
import org.json.*;
import java.util.*;

/** Bounded tab metadata. Only URLs/titles survive process death, never page passwords. */
final class BrowserSession {
    static final int LIMIT=8;
    static final class Tab {String id=UUID.randomUUID().toString(),url="",title="Новая вкладка";boolean home=true,homeCanReturn,desktop,loading;String error="",agent="",committedUrl="",committedTitle="";int progress,scrollX,scrollY;long used;Bundle state;WebView view;}
    final ArrayList<Tab> tabs=new ArrayList<Tab>();int selected;
    BrowserSession(String saved){try{JSONObject data=new JSONObject(saved);JSONArray list=data.getJSONArray("tabs");for(int i=0;i<Math.min(LIMIT,list.length());i++){JSONObject item=list.getJSONObject(i);Tab t=new Tab();String raw=item.optString("url");t.url=raw.isEmpty()?"":BrowserAddress.url(raw);t.title=item.optString("title","Новая вкладка");if(t.title.length()>160)t.title=t.title.substring(0,160);t.home=item.optBoolean("home",t.url.isEmpty());t.desktop=item.optBoolean("desktop",false);tabs.add(t);}selected=Math.max(0,Math.min(data.optInt("selected"),tabs.size()-1));}catch(Exception ignored){tabs.clear();}if(tabs.isEmpty())tabs.add(new Tab());}
    Tab current(){return tabs.get(selected);}
    Tab add(){if(tabs.size()>=LIMIT)throw new IllegalArgumentException("Можно открыть до 8 вкладок");Tab t=new Tab();tabs.add(t);selected=tabs.size()-1;return t;}
    String json(){try{JSONArray a=new JSONArray();for(Tab t:tabs)a.put(new JSONObject().put("url",t.url).put("title",t.title).put("home",t.home).put("desktop",t.desktop));return new JSONObject().put("selected",selected).put("tabs",a).toString();}catch(JSONException e){return "{}";}}
}
