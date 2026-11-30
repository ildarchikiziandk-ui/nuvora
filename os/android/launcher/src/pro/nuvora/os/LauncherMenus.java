package pro.nuvora.os;

import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

/** Real native dialogs for editing launcher data and choosing installed apps. */
final class LauncherMenus {
    static final int EXPORT=44,IMPORT=45;
    private final HomeActivity host;
    LauncherMenus(HomeActivity host){this.host=host;}
    private void changed(){host.rebuildApps();host.refreshTheme();}
    private void choose(String title,String[] labels,final Choice choice){new AlertDialog.Builder(host).setTitle(title).setItems(labels,new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int which){choice.select(which);}}).show();}
    private interface Choice{void select(int index);}
    void search(){
        LinearLayout box=new LinearLayout(host);box.setOrientation(LinearLayout.VERTICAL);int padding=(int)(20*host.getResources().getDisplayMetrics().density);box.setPadding(padding,0,padding,0);
        final EditText input=new EditText(host);input.setSingleLine(true);input.setHint("Название или пакет приложения");input.setText(host.query);
        final ListView list=new ListView(host);final ArrayList<ResolveInfo> results=new ArrayList<ResolveInfo>();
        final ArrayAdapter<String> adapter=new ArrayAdapter<String>(host,android.R.layout.simple_list_item_1,new ArrayList<String>());list.setAdapter(adapter);
        box.addView(input);box.addView(list,new LinearLayout.LayoutParams(-1,(int)(320*host.getResources().getDisplayMetrics().density)));
        final Runnable update=new Runnable(){@Override public void run(){host.query=input.getText().toString();host.rebuildApps();results.clear();results.addAll(host.apps);adapter.clear();for(ResolveInfo app:results)adapter.add(host.label(app));adapter.notifyDataSetChanged();}};
        input.addTextChangedListener(new TextWatcher(){@Override public void beforeTextChanged(CharSequence s,int start,int count,int after){}@Override public void onTextChanged(CharSequence s,int start,int before,int count){update.run();}@Override public void afterTextChanged(Editable s){}});
        final AlertDialog dialog=new AlertDialog.Builder(host).setTitle("Поиск приложений").setView(box).setNegativeButton("Закрыть",null)
            .setNeutralButton("Очистить",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){host.query="";host.rebuildApps();}}).create();
        list.setOnItemClickListener(new AdapterView.OnItemClickListener(){@Override public void onItemClick(AdapterView<?> parent,View v,int position,long id){host.openApp(results.get(position));dialog.dismiss();}});
        list.setOnItemLongClickListener(new AdapterView.OnItemLongClickListener(){@Override public boolean onItemLongClick(AdapterView<?> p,View v,int position,long id){appMenu(results.get(position));return true;}});
        update.run();dialog.show();input.requestFocus();dialog.getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE);
    }
    void sorting(){choose("Сортировка",new String[]{"По алфавиту","По последнему запуску","Сначала избранное"},new Choice(){@Override public void select(int i){host.state.set("sort",new String[]{"alpha","recent","favorites"}[i]);changed();}});}
    void appMenu(final ResolveInfo app){
        final String key=HomeActivity.key(app);final List<String> actions=new ArrayList<String>();
        actions.add("Открыть");actions.add(host.state.favorite(key)?"Убрать из избранного":"В избранное");actions.add("В начало избранного");actions.add("Добавить в папку");
        actions.add("О приложении");actions.add("Поделиться названием");
        if(!HomeActivity.NUVORA.equals(app.activityInfo.packageName))actions.add("Скрыть из меню");
        actions.add("Удалить через Android");
        choose(host.label(app),actions.toArray(new String[actions.size()]),new Choice(){@Override public void select(int i){
            String action=actions.get(i);
            try{
                if(i==0)host.openApp(app);
                else if(i==1){host.state.toggleFavorite(key);changed();}
                else if(i==2){host.state.firstFavorite(key);changed();}
                else if(i==3)addToFolder(app);
                else if(i==4)host.open(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:"+app.activityInfo.packageName)));
                else if(i==5){Intent share=new Intent(Intent.ACTION_SEND);share.setType("text/plain");share.putExtra(Intent.EXTRA_TEXT,host.label(app)+"\n"+app.activityInfo.packageName);host.open(Intent.createChooser(share,"Поделиться"));}
                else if(action.equals("Скрыть из меню")){host.state.hide(key,true);changed();}
                else host.open(new Intent(Intent.ACTION_DELETE,Uri.parse("package:"+app.activityInfo.packageName)));
            }catch(IllegalArgumentException e){host.message(e.getMessage());}
        }});
    }
    void chooseFavorite(){
        final ArrayList<ResolveInfo> available=new ArrayList<ResolveInfo>();for(ResolveInfo info:host.allApps)if(!host.state.hidden(HomeActivity.key(info)))available.add(info);
        if(available.isEmpty()){host.message("Нет установленных приложений для выбора");return;}
        String[] names=new String[available.size()];for(int i=0;i<names.length;i++)names[i]=host.label(available.get(i));
        choose("Закрепить приложение",names,new Choice(){@Override public void select(int i){host.state.firstFavorite(HomeActivity.key(available.get(i)));changed();}});
    }
    void hidden(){
        final ArrayList<ResolveInfo> available=new ArrayList<ResolveInfo>();for(ResolveInfo info:host.allApps)if(!HomeActivity.NUVORA.equals(info.activityInfo.packageName))available.add(info);
        String[] names=new String[available.size()];final boolean[] selected=new boolean[names.length];for(int i=0;i<names.length;i++){names[i]=host.label(available.get(i));selected[i]=host.state.hidden(HomeActivity.key(available.get(i)));}
        new AlertDialog.Builder(host).setTitle("Скрыть из меню и папок").setMultiChoiceItems(names,selected,new DialogInterface.OnMultiChoiceClickListener(){@Override public void onClick(DialogInterface d,int i,boolean checked){selected[i]=checked;}})
            .setNegativeButton("Отмена",null).setPositiveButton("Сохранить",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){List<String> values=new ArrayList<String>();for(int i=0;i<available.size();i++)if(selected[i])values.add(HomeActivity.key(available.get(i)));try{host.state.replaceHidden(values);changed();}catch(IllegalArgumentException e){host.message(e.getMessage());}}}).show();
    }
    private void askName(String title,String value,final NameAction action){
        final EditText input=new EditText(host);input.setSingleLine(true);input.setText(value);input.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(24)});
        final AlertDialog dialog=new AlertDialog.Builder(host).setTitle(title).setView(input).setNegativeButton("Отмена",null).setPositiveButton("Сохранить",null).create();dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(new View.OnClickListener(){@Override public void onClick(View v){try{action.apply(input.getText().toString().trim());changed();dialog.dismiss();}catch(IllegalArgumentException e){input.setError(e.getMessage());}}});
    }
    private interface NameAction{void apply(String name);}
    void createFolder(){askName("Новая папка","",new NameAction(){@Override public void apply(String name){host.state.createFolder(name);}});}
    void folder(final String name){
        final ArrayList<ResolveInfo> items=new ArrayList<ResolveInfo>();for(String key:host.state.folderApps(name)){ResolveInfo info=host.findApp(key,false);if(info!=null)items.add(info);}
        String[] labels=new String[items.size()];for(int i=0;i<labels.length;i++)labels[i]=host.label(items.get(i));
        new AlertDialog.Builder(host).setTitle(name).setItems(labels,new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int i){host.openApp(items.get(i));}})
            .setPositiveButton("Добавить",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){editFolderApps(name);}})
            .setNeutralButton("Управление",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){folderMenu(name);}}).setNegativeButton("Закрыть",null).show();
    }
    void folderMenu(final String name){choose(name,new String[]{"Состав папки","Переименовать","Удалить папку"},new Choice(){@Override public void select(int i){
        if(i==0)editFolderApps(name);
        else if(i==1)askName("Имя папки",name,new NameAction(){@Override public void apply(String value){host.state.renameFolder(name,value);}});
        else new AlertDialog.Builder(host).setTitle("Удалить папку «"+name+"»?").setMessage("Удаляется только папка рабочего стола. Приложения останутся установленными.").setNegativeButton("Отмена",null).setPositiveButton("Удалить папку",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){host.state.deleteFolder(name);changed();}}).show();
    }});}
    private void addToFolder(final ResolveInfo app){final List<String> names=host.state.folders();if(names.isEmpty()){host.message("Сначала создай папку на экране папок");host.home.page=3;host.home.invalidate();return;}
        choose("Добавить в папку",names.toArray(new String[names.size()]),new Choice(){@Override public void select(int i){try{host.state.folderApp(names.get(i),HomeActivity.key(app),true);changed();}catch(IllegalArgumentException e){host.message(e.getMessage());}}});}
    void editFolderApps(final String name){
        final ArrayList<ResolveInfo> available=new ArrayList<ResolveInfo>();for(ResolveInfo info:host.allApps)if(!host.state.hidden(HomeActivity.key(info)))available.add(info);
        final List<String> previous=host.state.folderApps(name);String[] names=new String[available.size()];final boolean[] checked=new boolean[names.length];
        for(int i=0;i<names.length;i++){names[i]=host.label(available.get(i));checked[i]=previous.contains(HomeActivity.key(available.get(i)));}
        new AlertDialog.Builder(host).setTitle(name).setMultiChoiceItems(names,checked,new DialogInterface.OnMultiChoiceClickListener(){@Override public void onClick(DialogInterface d,int i,boolean value){checked[i]=value;}})
            .setNegativeButton("Отмена",null).setPositiveButton("Сохранить",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){
                try{List<String> values=new ArrayList<String>();for(int i=0;i<available.size();i++)if(checked[i])values.add(HomeActivity.key(available.get(i)));host.state.replaceFolderApps(name,values);changed();}catch(IllegalArgumentException e){host.message(e.getMessage());}
            }}).show();
    }
    void customize(){choose("Оформление рабочего стола",new String[]{"Тема","Обои","Сетка приложений","Размер значков","Размер подписей","Показывать подписи","Часы: формат","Виджеты заметки и заряда","Системные жесты снизу"},new Choice(){@Override public void select(int i){
        if(i==0)theme();else if(i==1)wallpaper();else if(i==2)columns();else if(i==3)iconSize();else if(i==4)textSize();
        else if(i==5){host.state.set("labels",!host.state.labels());changed();}
        else if(i==6)clock();else if(i==7){host.state.set("widgets",!host.state.widgets());changed();}else navigation();
    }});}
    void navigation(){new AlertDialog.Builder(host).setTitle("Навигация жестами")
        .setMessage("Включи навигацию жестами в настройках Android. Снизу вверх — домой, вверх с удержанием — недавние приложения, от бокового края — назад. В оболочке свайп вверх открывает приложения, вниз по заголовку меню — рабочий стол. Оболочка не меняет системный режим навигации автоматически. На старой версии Android жесты могут отсутствовать.")
        .setNegativeButton("Закрыть",null).setPositiveButton("Настройки Android",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){host.open(new Intent(Settings.ACTION_SETTINGS));}}).show();}
    void theme(){choose("Тема",new String[]{"Светлая","Тёмная","Как в системе"},new Choice(){@Override public void select(int i){host.state.set("theme",new String[]{"light","dark","system"}[i]);changed();}});}
    void wallpaper(){choose("Обои",new String[]{"Бумага","Песочный оттенок","Однотонный фон"},new Choice(){@Override public void select(int i){host.state.set("wallpaper",new String[]{"paper","sand","plain"}[i]);changed();}});}
    void columns(){choose("Столбцы значков",new String[]{"3 столбца","4 столбца","5 столбцов"},new Choice(){@Override public void select(int i){host.state.set("columns",i+3);changed();}});}
    void iconSize(){choose("Размер значков",new String[]{"Компактный","Обычный","Крупный"},new Choice(){@Override public void select(int i){host.state.set("iconScale",new double[]{0.8,1,1.15}[i]);changed();}});}
    void textSize(){choose("Размер подписей",new String[]{"Меньше","Обычный","Крупнее"},new Choice(){@Override public void select(int i){host.state.set("textScale",new double[]{0.85,1,1.2}[i]);changed();}});}
    void clock(){choose("Формат часов",new String[]{"Как в системе","24 часа","12 часов"},new Choice(){@Override public void select(int i){host.state.set("clock",new String[]{"system","24","12"}[i]);changed();}});}
    void note(){
        final EditText input=new EditText(host);input.setMinLines(4);input.setMaxLines(10);input.setText(host.state.note());input.setHint("Твоя заметка");input.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(4000)});
        new AlertDialog.Builder(host).setTitle("Быстрая заметка").setView(input).setNegativeButton("Отмена",null)
            .setNeutralButton("Копировать",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){ClipboardManager manager=(ClipboardManager)host.getSystemService(android.content.Context.CLIPBOARD_SERVICE);manager.setPrimaryClip(ClipData.newPlainText("Nuvora",input.getText().toString()));}})
            .setPositiveButton("Сохранить",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){host.state.set("note",input.getText().toString());changed();}}).show();
    }
    void quickActions(){choose("Быстрые действия",new String[]{"Wi-Fi","Bluetooth","Экран и яркость","Звук","Батарея","Хранилище","Календарь","Домашний экран по умолчанию","Каталог F-Droid"},new Choice(){@Override public void select(int i){
        String[] actions={Settings.ACTION_WIFI_SETTINGS,Settings.ACTION_BLUETOOTH_SETTINGS,Settings.ACTION_DISPLAY_SETTINGS,Settings.ACTION_SOUND_SETTINGS,"android.intent.action.POWER_USAGE_SUMMARY",Settings.ACTION_INTERNAL_STORAGE_SETTINGS};
        if(i<actions.length)host.open(new Intent(actions[i]));else if(i==6)host.open(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN,Intent.CATEGORY_APP_CALENDAR));else if(i==7)host.open(new Intent("android.settings.HOME_SETTINGS"));else host.open(new Intent(Intent.ACTION_VIEW,Uri.parse("https://f-droid.org")));
    }});}
    void backup(){choose("Копия рабочего стола",new String[]{"Экспорт настроек и заметки","Импорт копии","Отменить последний импорт/сброс","Сбросить рабочий стол"},new Choice(){@Override public void select(int i){
        if(i==0){if(Build.VERSION.SDK_INT<19){host.message("Экспорт файла доступен с Android 4.4");return;}Intent intent=new Intent(Intent.ACTION_CREATE_DOCUMENT);intent.addCategory(Intent.CATEGORY_OPENABLE);intent.setType("application/json");intent.putExtra(Intent.EXTRA_TITLE,"Nuvora-layout.json");pick(intent,EXPORT);}
        else if(i==1){Intent intent=new Intent(Build.VERSION.SDK_INT>=19?Intent.ACTION_OPEN_DOCUMENT:Intent.ACTION_GET_CONTENT);intent.addCategory(Intent.CATEGORY_OPENABLE);intent.setType("*/*");pick(intent,IMPORT);}
        else if(i==2){host.message(host.state.undo()?"Предыдущие настройки восстановлены":"Нет сохранённого изменения для отмены");changed();}
        else new AlertDialog.Builder(host).setTitle("Сбросить рабочий стол?").setMessage("Будут сброшены оформление, избранное, папки, скрытые значки и заметка. Приложения Android останутся установленными.")
            .setNegativeButton("Отмена",null).setPositiveButton("Сбросить",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){host.state.reset();host.query="";host.favoritesOnly=false;changed();}}).show();
    }});}
    private void pick(Intent intent,int code){try{host.startActivityForResult(intent,code);}catch(Exception e){host.message("Системный выбор файла недоступен");}}
    void fileResult(final int request,final Uri uri){
        final String exported=host.state.exportJson();
        host.task(new Runnable(){@Override public void run(){try{
            if(request==EXPORT){OutputStream stream=host.getContentResolver().openOutputStream(uri);if(stream==null)throw new java.io.IOException("Файл недоступен");try(OutputStream out=stream){out.write(exported.getBytes("UTF-8"));}host.runOnUiThread(new Runnable(){@Override public void run(){if(!host.isFinishing())host.message("Копия сохранена");}});}
            else{InputStream stream=host.getContentResolver().openInputStream(uri);if(stream==null)throw new java.io.IOException("Файл недоступен");ByteArrayOutputStream bytes=new ByteArrayOutputStream();
                try(InputStream in=stream){byte[] buffer=new byte[8192];int n;while((n=in.read(buffer))!=-1){if(bytes.size()+n>1048576)throw new java.io.IOException("Копия больше 1 МБ");bytes.write(buffer,0,n);}}
                final String value=LauncherState.checked(new String(bytes.toByteArray(),"UTF-8"));
                host.runOnUiThread(new Runnable(){@Override public void run(){if(host.isFinishing())return;new AlertDialog.Builder(host).setTitle("Восстановить рабочий стол?").setMessage("Оформление, папки, избранное, скрытые значки и заметка будут заменены данными копии. Изменение можно отменить в разделе копирования.")
                    .setNegativeButton("Отмена",null).setPositiveButton("Восстановить",new DialogInterface.OnClickListener(){@Override public void onClick(DialogInterface d,int w){try{host.state.importJson(value);host.query="";changed();}catch(Exception e){host.message(e.getMessage());}}}).show();}});
            }
        }catch(final Exception e){host.runOnUiThread(new Runnable(){@Override public void run(){if(!host.isFinishing())host.message("Не удалось обработать копию: "+e.getMessage());}});}}});
    }
}
