package pro.nuvora.os;

import android.graphics.Color;
import android.graphics.Insets;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;

/** Loaded only on API 30+. System navigation remains owned by Android. */
final class GestureInsets {
    static void window(Window window){
        window.setDecorFitsSystemWindows(false);
        window.setStatusBarColor(Color.TRANSPARENT);window.setNavigationBarColor(Color.TRANSPARENT);
        window.setNavigationBarContrastEnforced(false);
    }
    static void attach(final HomeView home){
        home.setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener(){
            @Override public WindowInsets onApplyWindowInsets(View view,WindowInsets insets){
                Insets bars=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());
                Insets gestures=insets.getMandatorySystemGestureInsets();
                home.safeInsets(bars.left,bars.top,bars.right,Math.max(bars.bottom,gestures.bottom));
                return insets;
            }
        });
        home.requestApplyInsets();
    }
}
