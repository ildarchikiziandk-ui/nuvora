package pro.nuvora.os;
import android.app.*;
import android.content.*;
import android.os.*;
import android.telecom.*;
import java.util.*;

/** API23+ Telecom-bound service. Only Android with BIND_INCALL_SERVICE may bind. */
public class CallsService extends InCallService {
    static CallsService live;static final ArrayList<Call> calls=new ArrayList<Call>();static final HashSet<Runnable> listeners=new HashSet<Runnable>();
    final HashMap<Call,Call.Callback> callbacks=new HashMap<Call,Call.Callback>();
    @Override public void onCreate(){super.onCreate();live=this;if(Build.VERSION.SDK_INT>=26){NotificationChannel channel=new NotificationChannel("nuvora_calls","Звонки Nuvora",NotificationManager.IMPORTANCE_HIGH);channel.setDescription("Входящие и текущие звонки");channel.setLockscreenVisibility(Notification.VISIBILITY_PRIVATE);((NotificationManager)getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(channel);}}
    @Override public void onCallAdded(Call call){super.onCallAdded(call);calls.add(call);Call.Callback cb=new Call.Callback(){@Override public void onStateChanged(Call c,int state){changed();}@Override public void onDetailsChanged(Call c,Call.Details d){changed();}};callbacks.put(call,cb);call.registerCallback(cb);changed();if(call.getState()!=Call.STATE_RINGING){try{startActivity(new Intent(this,CallActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));}catch(Exception ignored){}}}
    @Override public void onCallRemoved(Call call){Call.Callback cb=callbacks.remove(call);if(cb!=null)call.unregisterCallback(cb);calls.remove(call);changed();super.onCallRemoved(call);}
    void changed(){for(Runnable listener:new ArrayList<Runnable>(listeners))listener.run();NotificationManager nm=(NotificationManager)getSystemService(NOTIFICATION_SERVICE);if(calls.isEmpty()){nm.cancel(201);return;}boolean ringing=false;for(Call c:calls)if(c.getState()==Call.STATE_RINGING)ringing=true;Intent ui=new Intent(this,CallActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_SINGLE_TOP);PendingIntent pending=PendingIntent.getActivity(this,201,ui,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);Notification.Builder b=Build.VERSION.SDK_INT>=26?new Notification.Builder(this,"nuvora_calls"):new Notification.Builder(this);b.setSmallIcon(R.drawable.nuvora_call_status).setContentTitle(ringing?"Входящий звонок":"Текущий звонок").setContentText("Открыть телефон Nuvora").setCategory(Notification.CATEGORY_CALL).setVisibility(Notification.VISIBILITY_PRIVATE).setOngoing(true).setContentIntent(pending).setPriority(Notification.PRIORITY_HIGH);if(ringing)b.setFullScreenIntent(pending,true);try{nm.notify(201,b.build());if(Build.VERSION.SDK_INT>=24&&!nm.areNotificationsEnabled())startActivity(ui);}catch(SecurityException ignored){try{startActivity(ui);}catch(Exception unavailable){}}}
    @Override public void onCallAudioStateChanged(CallAudioState audio){super.onCallAudioStateChanged(audio);for(Runnable r:new ArrayList<Runnable>(listeners))r.run();}
    @Override public void onBringToForeground(boolean showDialpad){super.onBringToForeground(showDialpad);try{startActivity(new Intent(this,CallActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));}catch(Exception ignored){}}
    @Override public void onDestroy(){for(Map.Entry<Call,Call.Callback> e:callbacks.entrySet())e.getKey().unregisterCallback(e.getValue());callbacks.clear();calls.clear();live=null;((NotificationManager)getSystemService(NOTIFICATION_SERVICE)).cancel(201);for(Runnable r:new ArrayList<Runnable>(listeners))r.run();super.onDestroy();}
}
