package pro.nuvora.os;

import android.Manifest;
import android.content.*;
import android.hardware.Camera;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.util.*;

/** Own still-camera UI; camera hardware is opened only while this screen is visible. */
@SuppressWarnings("deprecation")
public class CameraActivity extends AppBase implements SurfaceHolder.Callback {
    final java.util.concurrent.ExecutorService saver=java.util.concurrent.Executors.newSingleThreadExecutor();
    Camera camera;SurfaceView preview;TextView status;boolean surface,shooting,resumed;int cameraId;String flash="off";
    @Override public void onCreate(Bundle b){super.onCreate(b);title("Камера");status=text("Фото · разрешение запрашивается при использовании",13);root.addView(status);preview=new SurfaceView(this);root.addView(preview,new LinearLayout.LayoutParams(-1,0,1));preview.getHolder().addCallback(this);
        LinearLayout row=new LinearLayout(this);row.addView(button("↺ Камера",new Action(){public void run(){if(shooting)return;if(Camera.getNumberOfCameras()<2){message("Вторая камера отсутствует");return;}release();cameraId=(cameraId+1)%Camera.getNumberOfCameras();start();}}),new LinearLayout.LayoutParams(0,-2,1));row.addView(button("Вспышка",new Action(){public void run(){if(camera==null)return;try{Camera.Parameters p=camera.getParameters();List<String> supported=p.getSupportedFlashModes();String next=flash.equals("off")?"auto":"off";if(supported==null||!supported.contains(next)){message("Режим вспышки не поддерживается");return;}p.setFlashMode(next);camera.setParameters(p);flash=next;status.setText("Вспышка: "+flash);}catch(Exception e){message("Не удалось изменить вспышку");}}}),new LinearLayout.LayoutParams(0,-2,1));root.addView(row);
        root.addView(button("Снять фото",new Action(){public void run(){if(camera==null){permission();return;}if(shooting)return;shooting=true;try{Camera.Parameters p=camera.getParameters();if("auto".equals(p.getFocusMode()))camera.autoFocus(new Camera.AutoFocusCallback(){public void onAutoFocus(boolean success,Camera c){capture();}});else capture();}catch(Exception e){shooting=false;message("Не удалось сделать снимок");}}}));root.addView(button("Галерея",new Action(){public void run(){AppBase.launch(CameraActivity.this,"Gallery");}}));permission();}
    void permission(){if(Build.VERSION.SDK_INT>=23&&checkSelfPermission(Manifest.permission.CAMERA)!=android.content.pm.PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{Manifest.permission.CAMERA},91);return;}start();}
    @Override public void onRequestPermissionsResult(int code,String[] p,int[] result){super.onRequestPermissionsResult(code,p,result);if(code==91){if(result.length>0&&result[0]==0)start();else status.setText("Доступ к камере не разрешён. Кнопка съёмки позволит запросить его снова.");}}
    void start(){if(camera!=null||!surface||!resumed||isFinishing())return;if(Build.VERSION.SDK_INT>=23&&checkSelfPermission(Manifest.permission.CAMERA)!=0)return;try{if(Camera.getNumberOfCameras()==0){status.setText("Камера не найдена");return;}camera=Camera.open(cameraId);Camera.CameraInfo info=new Camera.CameraInfo();Camera.getCameraInfo(cameraId,info);int rotation=getWindowManager().getDefaultDisplay().getRotation()*90;int orientation=info.facing==Camera.CameraInfo.CAMERA_FACING_FRONT?(360-(info.orientation+rotation)%360)%360:(info.orientation-rotation+360)%360;camera.setDisplayOrientation(orientation);
        Camera.Parameters p=camera.getParameters();p.setPictureFormat(android.graphics.ImageFormat.JPEG);List<Camera.Size> sizes=p.getSupportedPreviewSizes();Camera.Size best=null;float target=preview.getHeight()>0?(float)preview.getHeight()/Math.max(1,preview.getWidth()):1.333f;float score=Float.MAX_VALUE;for(Camera.Size size:sizes){float s=Math.abs((float)size.width/size.height-target)*10+(size.width>1920?10:0)+Math.abs(size.width-1280)/10000f;if(s<score){score=s;best=size;}}if(best!=null)p.setPreviewSize(best.width,best.height);
        Camera.Size shot=null;for(Camera.Size size:p.getSupportedPictureSizes())if((long)size.width*size.height<=12000000&&(shot==null||(long)size.width*size.height>(long)shot.width*shot.height))shot=size;if(shot!=null)p.setPictureSize(shot.width,shot.height);
        List<String> focus=p.getSupportedFocusModes();if(focus!=null&&focus.contains(Camera.Parameters.FOCUS_MODE_AUTO))p.setFocusMode(Camera.Parameters.FOCUS_MODE_AUTO);p.setRotation(info.facing==Camera.CameraInfo.CAMERA_FACING_FRONT?(info.orientation+rotation)%360:(info.orientation-rotation+360)%360);camera.setParameters(p);camera.setPreviewDisplay(preview.getHolder());camera.startPreview();status.setText("Фото · Nuvora Camera");
    }catch(Exception e){release();status.setText("Камера недоступна. Закрой другое приложение камеры и попробуй снова.");}}
    void capture(){if(camera==null){shooting=false;return;}try{camera.takePicture(null,null,new Camera.PictureCallback(){public void onPictureTaken(final byte[] bytes,Camera c){saver.execute(new Runnable(){public void run(){File part=null;try{File dir=new File(getFilesDir(),"photos");if(!dir.isDirectory()&&!dir.mkdirs())throw new IOException();if(bytes==null||bytes.length>50000000)throw new IOException();String id=UUID.randomUUID().toString();part=new File(dir,id+".part");File target=new File(dir,id+".jpg");try(FileOutputStream out=new FileOutputStream(part)){out.write(bytes);out.getFD().sync();}if(!part.renameTo(target))throw new IOException();runOnUiThread(new Runnable(){public void run(){if(!isFinishing())status.setText("Фото сохранено в галерее Nuvora");}});}catch(Exception e){runOnUiThread(new Runnable(){public void run(){if(!isFinishing())message("Не удалось сохранить фото");}});}finally{if(part!=null)part.delete();runOnUiThread(new Runnable(){public void run(){shooting=false;try{if(camera!=null)camera.startPreview();}catch(Exception ignored){}}});}}});}});}catch(Exception e){shooting=false;message("Съёмка недоступна");}}
    @Override protected void onDestroy(){saver.shutdown();super.onDestroy();}
    void release(){if(camera!=null){try{camera.stopPreview();}catch(Exception ignored){}camera.release();camera=null;}shooting=false;}
    @Override public void surfaceCreated(SurfaceHolder h){surface=true;start();}
    @Override public void surfaceChanged(SurfaceHolder h,int f,int w,int height){if(!shooting){release();start();}}
    @Override public void surfaceDestroyed(SurfaceHolder h){surface=false;release();}
    @Override protected void onResume(){super.onResume();resumed=true;if(preview!=null)start();}
    @Override protected void onPause(){resumed=false;release();super.onPause();}
}
