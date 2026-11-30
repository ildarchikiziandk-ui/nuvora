package pro.nuvora.os;
import android.content.*;
import android.os.*;
import android.telecom.*;
import android.view.*;
import android.widget.*;
import java.util.*;

/** Incoming/ongoing audio-call UI. The modem, emergency handling and audio stay with Telecom. */
public class CallActivity extends AppBase {
    Call selected;final Runnable update=new Runnable(){public void run(){render();}};
    @Override public void onCreate(Bundle b){super.onCreate(b);getWindow().addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED|WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON);title("Звонок");scroll();render();}
    void render(){if(body==null)return;body.removeAllViews();if(selected==null||!CallsService.calls.contains(selected))selected=CallsService.calls.isEmpty()?null:CallsService.calls.get(0);for(Call candidate:CallsService.calls)if(candidate.getState()==Call.STATE_RINGING){selected=candidate;break;}if(selected==null){body.addView(text("Нет активных звонков",24));return;}
        for(final Call c:new ArrayList<Call>(CallsService.calls))if(c!=selected)add("Переключить звонок",new Action(){public void run(){selected=c;render();}});
        Call.Details details=selected.getDetails();String number=details!=null&&details.getHandle()!=null&&details.getHandlePresentation()==TelecomManager.PRESENTATION_ALLOWED?details.getHandle().getSchemeSpecificPart():"Скрытый номер";body.addView(text(number,30));final int state=selected.getState();body.addView(text(state==Call.STATE_RINGING?"Входящий звонок":state==Call.STATE_ACTIVE?"Разговор":state==Call.STATE_HOLDING?"На удержании":state==Call.STATE_DISCONNECTED?"Звонок завершён":"Соединение…",18));
        if(state==Call.STATE_RINGING)add("Ответить",new Action(){public void run(){selected.answer(VideoProfile.STATE_AUDIO_ONLY);}});
        add(state==Call.STATE_RINGING?"Отклонить":"Завершить",new Action(){public void run(){if(state==Call.STATE_RINGING)selected.reject(false,null);else selected.disconnect();}});
        final CallsService service=CallsService.live;if(service!=null){final CallAudioState audio=service.getCallAudioState();add(audio!=null&&audio.isMuted()?"Включить микрофон":"Выключить микрофон",new Action(){public void run(){service.setMuted(audio==null||!audio.isMuted());}});if(audio!=null){int[] routes={CallAudioState.ROUTE_EARPIECE,CallAudioState.ROUTE_SPEAKER,CallAudioState.ROUTE_BLUETOOTH,CallAudioState.ROUTE_WIRED_HEADSET};String[] names={"Динамик телефона","Громкая связь","Bluetooth","Проводная гарнитура"};for(int i=0;i<routes.length;i++)if((audio.getSupportedRouteMask()&routes[i])!=0){final int route=routes[i];add(names[i],new Action(){public void run(){service.setAudioRoute(route);}});}}}
        if(details!=null&&details.can(Call.Details.CAPABILITY_HOLD))add(state==Call.STATE_HOLDING?"Продолжить":"Удержать",new Action(){public void run(){if(state==Call.STATE_HOLDING)selected.unhold();else selected.hold();}});
        if(state==Call.STATE_ACTIVE){String[] keys={"1","2","3","4","5","6","7","8","9","*","0","#"};for(int r=0;r<4;r++){LinearLayout row=new LinearLayout(this);for(int col=0;col<3;col++){final char tone=keys[r*3+col].charAt(0);Button b=button(String.valueOf(tone),new Action(){public void run(){selected.playDtmfTone(tone);selected.stopDtmfTone();}});b.setOnTouchListener(new View.OnTouchListener(){public boolean onTouch(View v,android.view.MotionEvent e){if(selected==null)return true;if(e.getAction()==android.view.MotionEvent.ACTION_DOWN)selected.playDtmfTone(tone);else if(e.getAction()==android.view.MotionEvent.ACTION_UP||e.getAction()==android.view.MotionEvent.ACTION_CANCEL)selected.stopDtmfTone();return true;}});row.addView(b,new LinearLayout.LayoutParams(0,dp(48),1));}body.addView(row);}}
    }
    @Override protected void onResume(){super.onResume();CallsService.listeners.add(update);render();}
    @Override protected void onPause(){CallsService.listeners.remove(update);super.onPause();}
}
