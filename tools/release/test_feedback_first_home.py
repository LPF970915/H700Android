"""Replay the actual Android 10 Provision activity on a host PM fixture.

The unmodified BSP source serves as the negative control. A candidate added
at unlock invalidates a preference built during early package enumeration.
No emulator, Android device, public APK or host Java installation is needed.
"""
from pathlib import Path
from xml.etree import ElementTree as ET
import subprocess

SOURCE = 'src/com/android/provision/DefaultActivity.java'
BSP = 'a0fcd5c8bd0a65f82757a85485e406012dbe250a69cc2c56281294e4d9d727fc'
STUBS = {
    'android.os.UserHandle': 'public static final int USER_SYSTEM=0; public static int user; public static int myUserId(){return user;}',
    'android.os.Build': 'public static String PRODUCT;',
    'android.os.Bundle': '',
    'android.os.RemoteException': '',
    'android.util.Log': '''
        public static int w(String a,String b,Throwable t){return 0;}
        public static int w(String a,String b){return 0;}
        public static int i(String a,String b){return 0;}''',
    'android.content.ComponentName': '''
        public final String pkg,name;
        public ComponentName(String p,String n){pkg=p;name=n;}
        public ComponentName(Object o,Class<?> c){this("com.android.provision",c.getName());}
        public boolean equals(Object o) {
            return o instanceof ComponentName && pkg.equals(((ComponentName)o).pkg)
                && name.equals(((ComponentName)o).name);
        }
        public int hashCode(){return name.hashCode();}
    ''',
    'android.content.Intent': '''
        public static final String ACTION_MAIN="main",CATEGORY_HOME="home";
        public Intent(String s){if(!ACTION_MAIN.equals(s))throw new AssertionError();}
        public Intent addCategory(String s){if(!CATEGORY_HOME.equals(s))throw new AssertionError();return this;}
        public ComponentName resolveActivity(android.content.pm.PackageManager pm){return pm.resolve();}
    ''',
    'android.content.pm.ApplicationInfo': '''
        public static final int FLAG_SYSTEM=1;
        public int flags=1; public boolean enabled=true;
    ''',
    'android.content.pm.ActivityInfo': '''
        public boolean enabled=true,exported=true;
        public ApplicationInfo applicationInfo=new ApplicationInfo();
    ''',
    'android.provider.Settings': '''
        public static class Global {
            public static final String DEVICE_PROVISIONED="provisioned";
            public static int complete;
            public static boolean putInt(Object r,String k,int n){complete=n;return true;}
        }
        public static class Secure {
            public static final String USER_SETUP_COMPLETE="setup";
            public static int complete;
            public static int getInt(Object r,String k,int n){return complete;}
            public static boolean putInt(Object r,String k,int n){complete=n;return true;}
        }
    ''',
    'android.app.AppGlobals': '''
        public static android.content.pm.PackageManager pm;
        public static android.content.pm.PackageManager getPackageManager(){return pm;}
    ''',
    'android.app.Activity': '''
        public boolean finished;
        public android.content.ComponentName next;
        protected void onCreate(android.os.Bundle b){}
        public Object getContentResolver(){return this;}
        public android.content.pm.PackageManager getPackageManager(){return AppGlobals.pm;}
        public void finish(){
            if(finished || !AppGlobals.pm.retired)throw new AssertionError("setup loop");
            finished=true;
            next=AppGlobals.pm.resolve();
        }
    ''',
    'android.content.pm.PackageManager': '''
        public static class NameNotFoundException extends Exception {}
        public static final int COMPONENT_ENABLED_STATE_DISABLED=2,DONT_KILL_APP=1;
        public static final android.content.ComponentName HOME=new android.content.ComponentName(
                "com.overdevs.at4k","com.overdevs.at4k.MainActivity");
        public final ActivityInfo target=new ActivityInfo();
        public boolean retired;
        public int mode,calls;
        public java.util.Set<String> live=new java.util.HashSet<>(
                java.util.Arrays.asList("AT4K","Launcher3","Provision","Fallback","RGSP"));
        public java.util.Set<String> saved=new java.util.HashSet<>(
                java.util.Arrays.asList("AT4K","Launcher3","Provision","Fallback"));
        public void setComponentEnabledSetting(android.content.ComponentName c,int s,int k) {
            if(!c.name.equals("com.android.provision.DefaultActivity") || s!=2 || k!=1
                    || android.provider.Settings.Secure.complete!=1 || retired)
                throw new AssertionError("unsafe disable");
            retired=true;
            live.remove("Provision");
        }
        public ActivityInfo getActivityInfo(android.content.ComponentName c,int f)
                throws NameNotFoundException {
            if(!retired || !HOME.equals(c) || f!=0)throw new AssertionError("stale query");
            if(mode==4)throw new NameNotFoundException();
            return target;
        }
        public void setHomeActivity(android.content.ComponentName c,int user)
                throws android.os.RemoteException {
            if(!retired || !HOME.equals(c) || user!=0 || ++calls!=1)
                throw new AssertionError("invalid assignment");
            if(mode==9)throw new SecurityException();
            if(mode==10)throw new android.os.RemoteException();
            if(mode==11)throw new IllegalArgumentException();
            if(mode!=12)saved=new java.util.HashSet<>(live);
        }
        public android.content.ComponentName resolve(){
            return saved.containsAll(live)? HOME:null;
        }
    ''',
}

FIXTURE = '''
package com.android.provision;
import android.content.pm.PackageManager;
import android.provider.Settings;
import android.os.*;
public class Fixture {
    public static void main(String[] args){
        boolean original=Boolean.parseBoolean(args[0]);
        for(int mode=0;mode<14;mode++){
            Build.PRODUCT=mode==1 ? "other" : "roc_os_release_candidate";
            UserHandle.user=mode==2 ? 1 : 0;
            Settings.Secure.complete=mode==3 ? 1 : 0;
            Settings.Global.complete=0;
            PackageManager pm=android.app.AppGlobals.pm=new PackageManager();
            pm.mode=mode;
            if(mode==5)pm.target.exported=false;
            if(mode==6)pm.target.enabled=false;
            if(mode==7)pm.target.applicationInfo.enabled=false;
            if(mode==8)pm.target.applicationInfo.flags=0;
            if(mode==13)pm.live.add("extra");
            DefaultActivity activity=new DefaultActivity();
            activity.onCreate(null);
            boolean assigned=!original && (mode==0 || mode==13);
            int expectedCalls=!original && (mode==0 || mode>=9)?1:0;
            if(!activity.finished || Settings.Global.complete!=1 || Settings.Secure.complete!=1
                    || pm.calls!=expectedCalls || PackageManager.HOME.equals(activity.next)!=assigned)
                throw new AssertionError("case "+mode);
            if(assigned){
                pm.live.remove("RGSP"); // after the independent desktop pass
                if(!PackageManager.HOME.equals(pm.resolve()))throw new AssertionError("shrink");
            }
        }
    }
}
'''


def run_home_tests(work, native, source, jdk):
    from verify_002 import require, sha
    baseline = native/'packages/apps/Provision'/SOURCE
    require(sha(baseline) == BSP, 'Unrecognized original Provision')
    manifest = ET.parse(source/'AndroidManifest.xml').getroot()
    name = '{http://schemas.android.com/apk/res/android}name'
    perms = {p.attrib[name] for p in manifest.findall('uses-permission')}
    act = manifest.findall('application/activity')
    require(manifest.get('package') == 'com.android.provision' and len(act) == 1
            and act[0].get(name) == 'DefaultActivity'
            and perms == {'android.permission.'+p for p in (
                'WRITE_SETTINGS', 'WRITE_SECURE_SETTINGS', 'SET_PREFERRED_APPLICATIONS')},
            'Unexpected Provision privileges')
    filtered = act[0].find('intent-filter')
    require(filtered.get(name.replace('}name', '}priority')) == '1'
            and filtered.find('action').get(name) == 'android.intent.action.MAIN'
            and {e.attrib[name] for e in filtered.findall('category')} ==
                {'android.intent.category.'+c for c in ('DEFAULT','HOME','SETUP_WIZARD')},
            'Invalid Provision HOME registration')
    root = work/'first-home-test'
    files = []
    for qualified, body in STUBS.items():
        pkg, cls = qualified.rsplit('.', 1)
        f = root/(qualified.replace('.','/')+'.java')
        f.parent.mkdir(parents=True, exist_ok=True)
        parent = ' extends Exception' if cls == 'RemoteException' else ''
        f.write_text(f'package {pkg}; public class {cls}{parent} {{{body}}}\n')
        files.append(f)
    test = root/'Fixture.java'
    test.write_text(FIXTURE)
    for original, activity in [('true', baseline), ('false', source/SOURCE)]:
        dest = root/original
        dest.mkdir()
        subprocess.run([jdk/'bin/javac', '-proc:none', '-d', dest, *files, test, activity], check=True)
        subprocess.run([jdk/'bin/java', '-cp', dest, 'com.android.provision.Fixture', original],
                       check=True)
    return dict(original_stale_preference_reproduced=True, cases_per_source=14,
                assignment_before_finish=True, physical_verified=False)
