package pro.nuvora.os;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.View;
import android.widget.*;

/** Shared small native toolkit for the Nuvora applications. */
public abstract class AppBase extends Activity {
    LinearLayout root,body;int ink,bg,accent;Typeface font;
    interface Action {void run();}
    @Override public void onCreate(Bundle b){super.onCreate(b);LauncherState s=new LauncherState(getSharedPreferences("launcher",0));boolean dark=s.theme().equals("dark")||(s.theme().equals("system")&&(getResources().getConfiguration().uiMode&48)==32);
        setTheme(dark?R.style.Theme_NuvoraHome_Dark:R.style.Theme_NuvoraHome);ink=dark?0xfff1e8dc:0xff2b2520;bg=dark?0xff1d1916:0xfff4ede3;accent=0xffb5562f;
        font=Typeface.create("sans-serif",Typeface.NORMAL);
        root=new LinearLayout(this);root.setOrientation(1);root.setPadding(dp(22),dp(18),dp(22),dp(16));root.setBackgroundColor(bg);FrameLayout frame=new FrameLayout(this);frame.setBackgroundColor(bg);frame.setFitsSystemWindows(true);frame.addView(root,new FrameLayout.LayoutParams(-1,-1));setContentView(frame);
        if(android.os.Build.VERSION.SDK_INT>=21){getWindow().setStatusBarColor(bg);getWindow().setNavigationBarColor(bg);}
        if(android.os.Build.VERSION.SDK_INT>=23)getWindow().getDecorView().setSystemUiVisibility(dark?0:View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        body=new LinearLayout(this);body.setOrientation(1);
    }
    int dp(int n){return (int)(n*getResources().getDisplayMetrics().density+.5f);}
    TextView text(String value,int size){TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setTextColor(ink);t.setTypeface(font);t.setPadding(0,dp(10),0,dp(10));return t;}
    void title(String name){LinearLayout header=new LinearLayout(this);header.setGravity(android.view.Gravity.CENTER_VERTICAL);TextView back=text("‹",26);back.setGravity(android.view.Gravity.CENTER);back.setContentDescription("Назад");back.setOnClickListener(new View.OnClickListener(){public void onClick(View v){finish();}});header.addView(back,new LinearLayout.LayoutParams(dp(32),dp(54)));TextView h=text(name,24);h.setSingleLine(true);h.setEllipsize(android.text.TextUtils.TruncateAt.END);header.addView(h,new LinearLayout.LayoutParams(0,-2,1));root.addView(header);}
    void scroll(){ScrollView sv=new ScrollView(this);sv.setFillViewport(false);sv.addView(body);root.addView(sv,new LinearLayout.LayoutParams(-1,0,1));}
    Button button(String label,final Action action){Button b=new Button(this);b.setText(label);b.setTextColor(ink);b.setTypeface(font);b.setAllCaps(false);b.setMinHeight(dp(48));b.setTextSize(15);b.setPadding(dp(8),dp(6),dp(8),dp(6));
        android.graphics.drawable.StateListDrawable colors=new android.graphics.drawable.StateListDrawable();
        android.graphics.drawable.GradientDrawable normal=new android.graphics.drawable.GradientDrawable();normal.setColor(bg==0xff1d1916?0xff332b25:0xffeae1d5);normal.setCornerRadius(dp(10));
        android.graphics.drawable.GradientDrawable pressed=new android.graphics.drawable.GradientDrawable();pressed.setColor(bg==0xff1d1916?0xff594333:0xffd9c3ae);pressed.setCornerRadius(dp(10));
        colors.addState(new int[]{android.R.attr.state_pressed},pressed);colors.addState(new int[]{},normal);b.setBackgroundDrawable(new android.graphics.drawable.InsetDrawable(colors,dp(3)));b.setOnClickListener(new View.OnClickListener(){public void onClick(View v){action.run();}});return b;}
    void add(String label,Action action){body.addView(button(label,action));}
    EditText input(String hint){EditText e=new EditText(this);e.setTextColor(ink);e.setHintTextColor(0xff948678);e.setHint(hint);e.setTypeface(font);return e;}
    void message(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
    void open(Intent i){try{startActivity(i);}catch(Exception e){message("Нет приложения для этого действия");}}
    void confirm(String name,String message,final Action action){new AlertDialog.Builder(this).setTitle(name).setMessage(message).setNegativeButton("Отмена",null).setPositiveButton("Подтвердить",new android.content.DialogInterface.OnClickListener(){public void onClick(android.content.DialogInterface d,int w){action.run();}}).show();}
    static void launch(Activity from,String module){from.startActivity(new Intent().setClassName(from,"pro.nuvora.os.apps."+module));}
}
