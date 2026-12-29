// SPDX-License-Identifier: Apache-2.0
package com.roc.os.provisioning;
import android.app.role.RoleManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.hardware.usb.UsbManager;
import android.os.Build;
import android.os.Process;
import android.os.SystemClock;
import android.os.SystemProperties;
import android.os.UserHandle;
import android.provider.Settings;
import android.provider.MediaStore;
import android.content.ContentValues;
import android.content.ComponentName;
import android.database.Cursor;
import android.net.Uri;
import java.io.File;
import java.io.OutputStream;
import android.util.Log;
import android.view.inputmethod.InputMethodManager;
import java.io.FileInputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.MessageDigest;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
public final class ProvisionReceiver extends BroadcastReceiver {
 private static final String TAG="ROCProvisioning";
 private static final String HOME="com.overdevs.at4k";
 private static final String IME="com.android.inputmethod.leanback/.service.LeanbackImeService";
 private static final String NAV="com.roc.rgsp.navtrial/.NavigationService";
 @Override public void onReceive(Context c,Intent intent) {
  if(!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction()))return;
  if(!ProvisionPolicy.supported(Build.DEVICE,SystemProperties.get("persist.vendor.rgsp.input_profile"),SystemProperties.get("ro.roc.source64.round"),UserHandle.myUserId()))return;
  PendingResult pending=goAsync();
  new Thread(()->{Process.setThreadPriority(Process.THREAD_PRIORITY_BACKGROUND);
   try { configure(c.createDeviceProtectedStorageContext()); }
   catch(Exception e){Log.e(TAG,"Provisioning incomplete; retry next boot",e);}
   finally {pending.finish();}
  },"roc-provision").start();
 }
 private static void secure(Context c,String key,String value) {
  if(!Settings.Secure.putString(c.getContentResolver(),key,value)||!value.equals(Settings.Secure.getString(c.getContentResolver(),key)))throw new IllegalStateException("Secure setting not retained: "+key);
 }
 private static void global(Context c,String key,String value) {
  if(!Settings.Global.putString(c.getContentResolver(),key,value)||!value.equals(Settings.Global.getString(c.getContentResolver(),key)))throw new IllegalStateException("Global setting not retained: "+key);
 }
 private static void checkKeyboard(Context c)throws Exception {
  ApplicationInfo app=c.getPackageManager().getApplicationInfo("com.android.inputmethod.leanback",0);
  MessageDigest d=MessageDigest.getInstance("SHA-256");
  try(FileInputStream f=new FileInputStream(app.sourceDir)){byte[] buf=new byte[65536];for(int n;(n=f.read(buf))>0;)d.update(buf,0,n);}
  StringBuilder actual=new StringBuilder();for(byte b:d.digest())actual.append(String.format("%02x",b&255));
  String expected=new String(Files.readAllBytes(Paths.get("/system/etc/rgsp/leanback.sha256")),StandardCharsets.US_ASCII).trim();
  if(!actual.toString().equals(expected))throw new SecurityException("Keyboard image hash mismatch");
  InputMethodManager manager=c.getSystemService(InputMethodManager.class);
  if(manager==null||manager.getInputMethodList().stream().noneMatch(i->IME.equals(i.getId())))throw new IllegalStateException("Keyboard service unavailable");
 }
 private static void home(Context c)throws Exception {
  RoleManager roles=c.getSystemService(RoleManager.class);if(roles==null)throw new IllegalStateException("RoleManager unavailable");
  List<String> holders=roles.getRoleHoldersAsUser(RoleManager.ROLE_HOME,UserHandle.SYSTEM);
  if(!holders.isEmpty()&&!holders.contains(HOME))return;
  ApplicationInfo bundled=c.getPackageManager().getApplicationInfo(HOME,0);
  if((bundled.flags&ApplicationInfo.FLAG_SYSTEM)==0||!bundled.enabled)throw new IllegalStateException("Bundled HOME unavailable");
  if(holders.isEmpty()) {
   CountDownLatch done=new CountDownLatch(1);AtomicBoolean success=new AtomicBoolean();
   roles.addRoleHolderAsUser(RoleManager.ROLE_HOME,HOME,0,UserHandle.SYSTEM,c.getMainExecutor(),ok->{success.set(ok);done.countDown();});
   if(!done.await(5,TimeUnit.SECONDS)||!success.get())throw new IllegalStateException("HOME role assignment failed");
  }
  Intent i=new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME);
  ResolveInfo resolved=c.getPackageManager().resolveActivity(i,PackageManager.MATCH_DEFAULT_ONLY);
  if(resolved==null||resolved.activityInfo==null||!HOME.equals(resolved.activityInfo.packageName))throw new IllegalStateException("HOME resolution mismatch");
 }
 private static void networkDefaults(Context c) {
  String[][] defaults={{"captive_portal_https_url","https://connectivitycheck.platform.hicloud.com/generate_204"},
   {"captive_portal_http_url","http://connect.rom.miui.com/generate_204"},
   {"captive_portal_fallback_url","http://wifi.vivo.com.cn/generate_204"},
   {"captive_portal_other_fallback_urls","http://connect.rom.miui.com/generate_204"}};
  for(String[] item:defaults) {
   String old=Settings.Global.getString(c.getContentResolver(),item[0]);
   if(old==null||old.isEmpty())global(c,item[0],item[1]);
  }
 }
 private static void launcherEntries(Context c)throws Exception {
  PackageManager pm=c.getPackageManager();
  Intent homeIntent=new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME);
  ResolveInfo currentHome=pm.resolveActivity(homeIntent,PackageManager.MATCH_DEFAULT_ONLY);
  boolean at4kIsHome=currentHome!=null&&currentHome.activityInfo!=null&&HOME.equals(currentHome.activityInfo.packageName);
  for(String entry:ProvisionPolicy.hiddenLauncherEntries()) {
   ComponentName component=ComponentName.unflattenFromString(entry);
   if(component==null||HOME.equals(component.getPackageName()))throw new SecurityException("Invalid hidden entry");
   if(!at4kIsHome&&"com.roc.rgsp.launcher".equals(component.getPackageName()))continue;
   try {pm.getActivityInfo(component,PackageManager.MATCH_DISABLED_COMPONENTS);}
   catch(PackageManager.NameNotFoundException absent){continue;}
   pm.setComponentEnabledSetting(component,PackageManager.COMPONENT_ENABLED_STATE_DISABLED,PackageManager.DONT_KILL_APP);
   if(pm.getComponentEnabledSetting(component)!=PackageManager.COMPONENT_ENABLED_STATE_DISABLED)throw new IllegalStateException("Launcher entry state not retained: "+entry);
  }
 }
 private static void publishWallpapers(Context c)throws Exception {
  File[] originals=new File("/system/media/wallpapers").listFiles();
  if(originals==null)throw new IllegalStateException("Bundled wallpaper directory unavailable");
  Uri collection=MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);
  String relative="Pictures/Wallpapers/";
  for(File source:originals) {
   if(!source.isFile()||!source.getName().endsWith(".jpg"))continue;
   try(Cursor found=c.getContentResolver().query(collection,new String[]{MediaStore.Images.Media._ID,MediaStore.Images.Media.IS_PENDING,MediaStore.Images.Media.OWNER_PACKAGE_NAME},
       MediaStore.Images.Media.RELATIVE_PATH+"=? AND "+MediaStore.Images.Media.DISPLAY_NAME+"=?",
       new String[]{relative,source.getName()},null)) {
    if(found==null)throw new IllegalStateException("MediaStore unavailable");
    if(found.moveToFirst()) {
     if(found.getInt(1)==0)continue;
     if(!c.getPackageName().equals(found.getString(2)))continue;
     // Recover only our own unpublished row after an interrupted first copy.
     Uri abandoned=android.content.ContentUris.withAppendedId(collection,found.getLong(0));
     c.getContentResolver().delete(abandoned,null,null);
    }
   }
   ContentValues values=new ContentValues();values.put(MediaStore.Images.Media.DISPLAY_NAME,source.getName());
   values.put(MediaStore.Images.Media.MIME_TYPE,"image/jpeg");values.put(MediaStore.Images.Media.RELATIVE_PATH,relative);
   values.put(MediaStore.Images.Media.IS_PENDING,1);
   Uri created=c.getContentResolver().insert(collection,values);
   if(created==null)throw new IllegalStateException("Wallpaper insert refused");
   boolean committed=false;
   try {
    MessageDigest original=MessageDigest.getInstance("SHA-256"),actual=MessageDigest.getInstance("SHA-256");
    try(FileInputStream input=new FileInputStream(source);OutputStream output=c.getContentResolver().openOutputStream(created,"w")) {
     if(output==null)throw new IllegalStateException("Wallpaper output unavailable");
     byte[] buffer=new byte[65536];for(int n;(n=input.read(buffer))>0;){original.update(buffer,0,n);output.write(buffer,0,n);}
    }
    try(java.io.InputStream input=c.getContentResolver().openInputStream(created)) {
     if(input==null)throw new IllegalStateException("Wallpaper readback unavailable");
     byte[] buffer=new byte[65536];for(int n;(n=input.read(buffer))>0;)actual.update(buffer,0,n);
    }
    if(!MessageDigest.isEqual(original.digest(),actual.digest()))throw new IllegalStateException("Wallpaper hash mismatch");
    values.clear();values.put(MediaStore.Images.Media.IS_PENDING,0);
    if(c.getContentResolver().update(created,values,null,null)!=1)throw new IllegalStateException("Wallpaper publish refused");
    committed=true;
   } finally {if(!committed)c.getContentResolver().delete(created,null,null);}
  }
 }
 // Android 10 stores the unlocked reconnect policy separately from the boot
 // gadget. Leave ADB, secure-screen gating and any later user choices to Android.
 private static void usbDefault(Context c) {
  UsbManager usb=c.getSystemService(UsbManager.class);
  if(usb==null)throw new IllegalStateException("USB service unavailable");
  if(usb.getScreenUnlockedFunctions()!=UsbManager.FUNCTION_NONE)return;
  usb.setScreenUnlockedFunctions(UsbManager.FUNCTION_MTP);
  // UsbDeviceManager applies this through its handler on another thread.
  for(int i=0;i<20;i++) {
   SystemClock.sleep(50);
   if(usb.getScreenUnlockedFunctions()!=UsbManager.FUNCTION_NONE)return;
  }
  throw new IllegalStateException("USB default not retained");
 }
 private interface Action { void run() throws Exception; }
 private static boolean once(SharedPreferences state,String key,Action action) {
  if(state.getBoolean(key,false))return true;
  try {
   action.run();
   if(!state.edit().putBoolean(key,true).commit())throw new IllegalStateException("Cannot persist "+key);
   return true;
  } catch(Exception e) {
   Log.w(TAG,"Retry "+key+" on next boot",e);
   return false;
  }
 }
 private static void navigation(Context c)throws Exception {
  c.getPackageManager().getServiceInfo(ComponentName.unflattenFromString(NAV),0);
  String enabled=Settings.Secure.getString(c.getContentResolver(),Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
  secure(c,Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES,ProvisionPolicy.addComponent(enabled,NAV));
  secure(c,Settings.Secure.ACCESSIBILITY_ENABLED,"1");
 }
 private static void keyboard(Context c)throws Exception {
  checkKeyboard(c);
  String enabled=Settings.Secure.getString(c.getContentResolver(),Settings.Secure.ENABLED_INPUT_METHODS);
  secure(c,Settings.Secure.ENABLED_INPUT_METHODS,ProvisionPolicy.defaultKeyboardList(enabled,IME));
  secure(c,Settings.Secure.DEFAULT_INPUT_METHOD,IME);
  secure(c,"show_ime_with_hard_keyboard","1");
 }
 private static void names(Context c) {
  if(ProvisionPolicy.reservedName(Settings.Global.getString(c.getContentResolver(),"device_name")))global(c,"device_name","ROC OS");
  if(ProvisionPolicy.reservedName(Settings.Secure.getString(c.getContentResolver(),"bluetooth_name")))secure(c,"bluetooth_name","ROC OS");
 }
 private static void configure(Context c) {
  SharedPreferences state=c.getSharedPreferences("roc_defaults_v1",Context.MODE_PRIVATE);
  boolean fresh=ProvisionPolicy.fresh(state.getBoolean("complete",false),
    Settings.Global.getInt(c.getContentResolver(),"roc_factory_legacy_complete",0)==1);
  if(!fresh)return;
  // Keep independent work moving if a service is late. Retain the old marker
  // names so an interrupted installation does not reapply user preferences.
  boolean navReady=once(state,"navigation_default_v1",()->navigation(c));
  boolean homeReady=once(state,"home_default_v1",()->home(c));
  boolean imeReady=once(state,"keyboard_default_v1",()->keyboard(c));
  boolean networkReady=once(state,"network_default_v1",()->networkDefaults(c));
  boolean usbReady=once(state,"usb_mtp_default_v1",()->usbDefault(c));
  boolean namesReady=once(state,"names_default_v1",()->names(c));
  boolean desktopReady=homeReady&&once(state,"minimal_desktop_v1",()->launcherEntries(c));
  boolean setupReady=navReady&&homeReady&&imeReady&&once(state,"setup_flags_v1",()->{
   global(c,Settings.Global.DEVICE_PROVISIONED,"1");
   secure(c,Settings.Secure.USER_SETUP_COMPLETE,"1");
  });
  boolean wallpapersReady=once(state,"wallpapers_v1",()->publishWallpapers(c));
  if(setupReady&&networkReady&&usbReady&&namesReady&&desktopReady&&wallpapersReady) {
   if(!state.edit().putBoolean("complete",true).commit())throw new IllegalStateException("Completion state not committed");
   Log.i(TAG,"Defaults complete");
  }
 }
}
