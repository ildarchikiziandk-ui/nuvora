package pro.nuvora.os;

import android.content.ComponentName;
import android.content.SharedPreferences;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** Bounded local launcher data. Imports are validated before any preference changes. */
final class LauncherState {
    private final SharedPreferences preferences;
    private JSONObject data;
    LauncherState(SharedPreferences preferences) {
        this.preferences=preferences;
        try{data=validate(new JSONObject(preferences.getString("layout","{}")));}
        catch(Exception ignored){data=defaults();}
        if(!preferences.getBoolean("minimal06",false)){
            try{if(data.optString("wallpaper").equals("paper"))data.put("wallpaper","plain");if(data.optString("note").isEmpty())data.put("widgets",false);}catch(JSONException ignored){}
            preferences.edit().putBoolean("minimal06",true).apply();save();
        }
    }
    private static JSONObject defaults(){
        JSONObject d=new JSONObject();
        try{d.put("version",1).put("theme","light").put("columns",4).put("iconScale",1.0).put("textScale",1.0)
            .put("labels",true).put("widgets",false).put("wallpaper","plain").put("clock","system").put("sort","alpha")
            .put("note","").put("favorites",new JSONArray()).put("hidden",new JSONArray()).put("folders",new JSONArray()).put("recent",new JSONObject());}
        catch(JSONException e){throw new IllegalStateException(e);}return d;
    }
    private void save(){preferences.edit().putString("layout",data.toString()).apply();}
    String theme(){return data.optString("theme","light");}
    int columns(){return data.optInt("columns",4);}
    float iconScale(){return (float)data.optDouble("iconScale",1);}
    float textScale(){return (float)data.optDouble("textScale",1);}
    boolean labels(){return data.optBoolean("labels",true);}
    boolean widgets(){return data.optBoolean("widgets",true);}
    String wallpaper(){return data.optString("wallpaper","paper");}
    String clock(){return data.optString("clock","system");}
    String sort(){return data.optString("sort","alpha");}
    String note(){return data.optString("note","");}
    void set(String name,Object value){
        try{JSONObject candidate=new JSONObject(data.toString());candidate.put(name,value);data=validate(candidate);save();}
        catch(JSONException e){throw new IllegalArgumentException(e.getMessage());}
    }
    static String normalized(String value){return value.toLowerCase(new Locale("ru")).replace('ё','е').trim();}
    private static boolean component(String value){
        if(value==null||value.length()>512)return false;
        ComponentName c=ComponentName.unflattenFromString(value);
        return c!=null&&c.getPackageName().matches("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z0-9_]+)+")
                &&c.getClassName().matches("[A-Za-z_$][A-Za-z0-9_.$]*");
    }
    private static JSONArray cleanComponents(JSONArray input,int max) throws JSONException {
        if(input.length()>max)throw new JSONException("Слишком много приложений");
        JSONArray result=new JSONArray();Set<String> seen=new HashSet<String>();
        for(int i=0;i<input.length();i++){Object value=input.get(i);if(!(value instanceof String)||!component((String)value))throw new JSONException("Неверный идентификатор приложения");
            String canonical=ComponentName.unflattenFromString((String)value).flattenToString();if(seen.add(canonical))result.put(canonical);}
        return result;
    }
    private static boolean oneOf(String value,String... options){for(String s:options)if(s.equals(value))return true;return false;}
    private static JSONObject validate(JSONObject input) throws JSONException {
        if(input.length()==0)return defaults();
        if(input.optInt("version",-1)!=1)throw new JSONException("Неподдерживаемая версия копии");
        JSONObject out=defaults();String[] enums={"theme","wallpaper","clock","sort"};
        for(String key:enums){if(input.has(key)&&!(input.get(key) instanceof String))throw new JSONException("Неверное поле "+key);out.put(key,input.optString(key,out.getString(key)));}
        if(!oneOf(out.getString("theme"),"light","dark","system")||!oneOf(out.getString("wallpaper"),"paper","sand","plain")
            ||!oneOf(out.getString("clock"),"system","12","24")||!oneOf(out.getString("sort"),"alpha","recent","favorites"))throw new JSONException("Неизвестный вариант настройки");
        String[] numbers={"columns","iconScale","textScale"};
        for(String key:numbers)if(input.has(key)){if(!(input.get(key) instanceof Number))throw new JSONException("Неверное число "+key);out.put(key,input.get(key));}
        double cols=out.getDouble("columns"),icon=out.getDouble("iconScale"),text=out.getDouble("textScale");
        if(cols!=Math.floor(cols)||cols<3||cols>5||Double.isNaN(icon)||icon<0.8||icon>1.15||Double.isNaN(text)||text<0.85||text>1.2)throw new JSONException("Размеры вне допустимого диапазона");
        for(String key:new String[]{"labels","widgets"})if(input.has(key)){if(!(input.get(key) instanceof Boolean))throw new JSONException("Неверное поле "+key);out.put(key,input.getBoolean(key));}
        if(input.has("note")){if(!(input.get("note") instanceof String)||input.getString("note").length()>4000)throw new JSONException("Заметка слишком длинная");out.put("note",input.getString("note"));}
        for(String key:new String[]{"favorites","hidden"})if(input.has(key))out.put(key,cleanComponents(input.getJSONArray(key),key.equals("favorites")?40:2000));
        JSONArray folders=input.optJSONArray("folders");Set<String> names=new HashSet<String>();JSONArray cleanFolders=new JSONArray();
        if(input.has("folders")&&folders==null)throw new JSONException("Неверный список папок");
        if(folders!=null){if(folders.length()>12)throw new JSONException("Не больше 12 папок");
            for(int i=0;i<folders.length();i++){JSONObject f=folders.getJSONObject(i);String name=f.getString("name").trim();
                if(name.isEmpty()||name.length()>24||name.matches("(?s).*[\\p{Cntrl}].*")||!names.add(normalized(name)))throw new JSONException("Неверное или повторяющееся имя папки");
                cleanFolders.put(new JSONObject().put("name",name).put("apps",cleanComponents(f.getJSONArray("apps"),100)));}}
        out.put("folders",cleanFolders);
        JSONObject recent=input.optJSONObject("recent"),cleanRecent=new JSONObject();
        if(input.has("recent")&&recent==null)throw new JSONException("Неверная история запуска");
        if(recent!=null){if(recent.length()>2000)throw new JSONException("История слишком большая");Iterator<String> keys=recent.keys();
            while(keys.hasNext()){String key=keys.next();Object value=recent.get(key);if(!component(key)||!(value instanceof Number))throw new JSONException("Неверная история запуска");
                long time=((Number)value).longValue();if(time<0||time>System.currentTimeMillis()+86400000L)throw new JSONException("Неверное время запуска");cleanRecent.put(key,time);}}
        out.put("recent",cleanRecent);return out;
    }
    private List<String> list(String key){List<String> result=new ArrayList<String>();JSONArray array=data.optJSONArray(key);if(array!=null)for(int i=0;i<array.length();i++)result.add(array.optString(i));return result;}
    List<String> favorites(){return list("favorites");}
    private boolean contains(String field,String key){JSONArray values=data.optJSONArray(field);for(int i=0;i<values.length();i++)if(key.equals(values.optString(i)))return true;return false;}
    boolean favorite(String key){return contains("favorites",key);}
    boolean hidden(String key){return contains("hidden",key);}
    void toggleFavorite(String key){List<String> values=favorites();if(!values.remove(key)){if(values.size()>=40)throw new IllegalArgumentException("Не больше 40 избранных приложений");values.add(key);}set("favorites",new JSONArray(values));}
    void firstFavorite(String key){List<String> values=favorites();values.remove(key);values.add(0,key);if(values.size()>40)values.remove(values.size()-1);set("favorites",new JSONArray(values));}
    void hide(String key,boolean hide){List<String> values=list("hidden");values.remove(key);if(hide)values.add(key);set("hidden",new JSONArray(values));}
    long lastLaunch(String key){return data.optJSONObject("recent").optLong(key,0);}
    void launched(String key){try{data.getJSONObject("recent").put(key,System.currentTimeMillis());save();}catch(JSONException ignored){}}
    List<String> folders(){List<String> result=new ArrayList<String>();JSONArray folders=data.optJSONArray("folders");for(int i=0;i<folders.length();i++)result.add(folders.optJSONObject(i).optString("name"));return result;}
    private JSONObject folder(String name){JSONArray array=data.optJSONArray("folders");for(int i=0;i<array.length();i++){JSONObject f=array.optJSONObject(i);if(name.equals(f.optString("name")))return f;}return null;}
    List<String> folderApps(String name){List<String> result=new ArrayList<String>();JSONObject f=folder(name);if(f!=null){JSONArray a=f.optJSONArray("apps");for(int i=0;i<a.length();i++)result.add(a.optString(i));}return result;}
    void createFolder(String name){try{JSONObject next=new JSONObject(data.toString());next.getJSONArray("folders").put(new JSONObject().put("name",name).put("apps",new JSONArray()));data=validate(next);save();}catch(JSONException e){throw new IllegalArgumentException(e.getMessage());}}
    void renameFolder(String name,String newName){try{JSONObject next=new JSONObject(data.toString());JSONArray a=next.getJSONArray("folders");for(int i=0;i<a.length();i++)if(a.getJSONObject(i).getString("name").equals(name))a.getJSONObject(i).put("name",newName);data=validate(next);save();}catch(JSONException e){throw new IllegalArgumentException(e.getMessage());}}
    void deleteFolder(String name){JSONArray next=new JSONArray(),a=data.optJSONArray("folders");for(int i=0;i<a.length();i++)if(!name.equals(a.optJSONObject(i).optString("name")))next.put(a.optJSONObject(i));set("folders",next);}
    void folderApp(String name,String key,boolean add){try{JSONObject next=new JSONObject(data.toString());JSONArray folders=next.getJSONArray("folders");boolean found=false;
        for(int i=0;i<folders.length();i++){JSONObject f=folders.getJSONObject(i);if(!name.equals(f.getString("name")))continue;found=true;JSONArray before=f.getJSONArray("apps"),after=new JSONArray();
            for(int j=0;j<before.length();j++)if(!key.equals(before.getString(j)))after.put(before.getString(j));if(add)after.put(key);f.put("apps",after);}
        if(!found)throw new JSONException("Папка не найдена");data=validate(next);save();}catch(JSONException e){throw new IllegalArgumentException(e.getMessage());}}
    void replaceHidden(List<String> values){set("hidden",new JSONArray(values));}
    void replaceFolderApps(String name,List<String> values){try{JSONObject next=new JSONObject(data.toString());JSONArray a=next.getJSONArray("folders");boolean found=false;
        for(int i=0;i<a.length();i++)if(name.equals(a.getJSONObject(i).getString("name"))){a.getJSONObject(i).put("apps",new JSONArray(values));found=true;}
        if(!found)throw new JSONException("Папка не найдена");data=validate(next);save();}catch(JSONException e){throw new IllegalArgumentException(e.getMessage());}}
    String exportJson(){return data.toString();}
    static String checked(String value) throws JSONException {
        if(value==null||value.length()>1048576)throw new JSONException("Копия слишком большая");JSONObject parsed=new JSONObject(value);
        if(!parsed.has("version"))throw new JSONException("Это не копия Nuvora Home");return validate(parsed).toString();
    }
    void importJson(String value) throws JSONException {
        if(value==null||value.length()>1048576)throw new JSONException("Копия слишком большая");JSONObject parsed=new JSONObject(checked(value));
        preferences.edit().putString("undo",data.toString()).putString("layout",parsed.toString()).apply();data=parsed;
    }
    void reset(){preferences.edit().putString("undo",data.toString()).apply();data=defaults();save();}
    boolean undo(){String value=preferences.getString("undo",null);if(value==null)return false;try{JSONObject previous=validate(new JSONObject(value));preferences.edit().remove("undo").apply();data=previous;save();return true;}catch(JSONException e){return false;}}
}
