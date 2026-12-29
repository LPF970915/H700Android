"""Run through the H700Feedback targets. No handset or network is involved."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def run(*args, **kwargs):
    subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def input_regressions(repo, jdk, root):
    """Exercise the public inputs and the legacy geometry regression suite."""
    manifest = json.loads((repo / 'build-support/public/source-manifest.json').read_bytes())
    prefix = 'device/roc/roc_os_release_candidate/Lid/'
    lid = {}
    for entry in manifest['files']:
        if not entry['path'].startswith(prefix):
            continue
        path = (repo / entry['input']['path']).resolve()
        if (entry['input']['kind'] != 'repository' or not path.is_relative_to(repo)
                or hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']
                or path.stat().st_size != entry['bytes'] or path.name in lid):
            raise ValueError('Unexpected public Hall input')
        lid[path.name] = path
    if set(lid) != {'Android.mk', 'AndroidManifest.xml', 'BootReceiver.java', 'LidService.java',
                    'LidProfile.java', 'LidState.java'}:
        raise ValueError('Incomplete public Hall sources')
    if ('1.3-twelve-model' not in lid['AndroidManifest.xml'].read_text()
            or 'LidProfile.supported(property("ro.boot.roc_model")' not in lid['LidService.java'].read_text()
            or 'property("ro.boot.roc_clamshell")' not in lid['LidService.java'].read_text()):
        raise ValueError('Hall service must follow explicit boot selection')
    tools = repo / 'tools'
    nav = repo / 'android/h700-android10/device/roc/rgsp/RGSPNavigation/src/com/roc/rgsp/navtrial'
    tests = tools / 'navigation_tests/com/roc/rgsp/navtrial'
    names = ('Direction', 'PointerPosition', 'FocusIdentity')
    classes = root / 'inputs'
    classes.mkdir()
    run(jdk / 'javac', '--release', '8', '-encoding', 'UTF-8', '-d', classes,
        lid['LidProfile.java'], lid['LidState.java'],
        tools / 'boot_selector/twelve_model/lid/LidProfileTest.java',
        tools / 'lid_tests/UniversalLidStateTest.java',
        *(nav / (name + '.java') for name in names),
        *(tests / (name + 'Test.java') for name in names))
    checks = {}
    for name in ('lid.LidProfile', 'lid.UniversalLidState', *('navtrial.' + n for n in names)):
        output = subprocess.check_output([jdk / 'java', '-cp', classes, 'com.roc.rgsp.' + name + 'Test'],
                                         text=True)
        print(output.strip())
        if name.startswith('lid.'):
            checks[name] = int(re.search(r'PASS checks=(\d+)', output).group(1))
    src64 = root / 'source64-nav'
    run(sys.executable, '-B', tools / 'navigation_tests/run_source64.py',
        '--work', src64, '--javac', jdk / 'javac', '--java', jdk / 'java')
    result = json.loads((src64 / 'result.json').read_bytes())
    if not result['passed'] or not result['all_manifest_and_test_inputs_unchanged']:
        raise ValueError('Navigation regressions failed')
    return dict(checks, legacy_geometry=len(names), source64={key: result[key] for key in (
        'axis_checks', 'service_fragment_checks', 'resume_checks', 'key_navigation_checks',
        'key_wrapper_checks', 'manifest_sha256')})


def run_android_tests(repo, base, work):
    root = work / 'android-tests'
    root.mkdir()
    overlay = repo / 'build-support/public/overlay'
    jdk = base / 'prebuilts/jdk/jdk9/linux-x86/bin'
    wifi = 'frameworks/opt/net/wifi/service/java/com/android/server/wifi'
    receiver = ('android/h700-android10/device/roc/roc_os_release_candidate/Provisioning'
                '/src/com/roc/os/provisioning/ProvisionReceiver.java')
    src = root / 'src'

    def source(rel, content):
        path = src / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    # Compile the full shipped parser with the constants from the pinned Android
    # ScanResult class and lightweight host replacements for platform services.
    scan = (base / 'frameworks/base/wifi/java/android/net/wifi/ScanResult.java').read_text()
    ints = re.findall(r'public static final int (?:PROTOCOL|KEY_MGMT|CIPHER)_[A-Z0-9_]+ ?= [^;]+;', scan)
    eids = re.findall(r'public static final int EID_[A-Z0-9_]+ ?= [^;]+;', scan)
    source('android/net/wifi/ScanResult.java',
           'package android.net.wifi; public class ScanResult {\n' + '\n'.join(ints)
           + '\npublic static class InformationElement {\n' + '\n'.join(eids)
           + '\npublic int id; public byte[] bytes; }}\n')
    source('android/os/Build.java', '''package android.os; public class Build {
        public static final String PRODUCT = System.getProperty("roc.product");
    }''')
    source('android/util/Log.java', '''package android.util; public class Log {
        public static int e(String t, String m) { return 0; }
        public static int w(String t, String m) { return 0; }
    }''')
    source('com/android/server/wifi/hotspot2/NetworkDetail.java',
           '''package com.android.server.wifi.hotspot2; public class NetworkDetail {
               public enum HSRelease { R1, R2, Unknown }
               public enum Ant { Placeholder }
           }''')
    source('WifiFixture.java', '''import android.net.wifi.ScanResult.InformationElement;
import com.android.server.wifi.util.InformationElementUtil.Capabilities;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.BitSet;

public class WifiFixture {
    private static InformationElement rsn(int... akms) {
        ByteBuffer data = ByteBuffer.allocate(14 + akms.length * 4)
                .order(ByteOrder.LITTLE_ENDIAN);
        data.putShort((short) 1);
        data.putInt(0x04ac0f00);
        data.putShort((short) 1).putInt(0x04ac0f00);
        data.putShort((short) akms.length);
        for (int akm : akms) data.putInt((akm << 24) | 0x00ac0f00);
        InformationElement element = new InformationElement();
        element.id = InformationElement.EID_RSN;
        element.bytes = data.array();
        return element;
    }

    private static String scan(InformationElement... elements) {
        BitSet beacon = new BitSet();
        beacon.set(4);
        Capabilities caps = new Capabilities();
        caps.from(elements, beacon, false);
        return caps.generateCapabilitiesString();
    }

    private static void check(boolean expectedSae, String expected, int... akms) {
        String capabilities = scan(rsn(akms));
        if (capabilities.contains("SAE") != expectedSae || !capabilities.contains(expected)) {
            throw new AssertionError(capabilities + " expected " + expected
                    + " and SAE=" + expectedSae);
        }
    }

    public static void main(String[] args) {
        boolean unmodified = Boolean.parseBoolean(args[0]);
        check(unmodified, "PSK", 2, 8);
        check(unmodified, "PSK", 8, 2);
        check(unmodified, "PSK", 2, 9);
        check(false, "PSK", 2);
        check(true, "SAE", 8);
        check(true, "SAE", 9);
        check(true, "SAE", 8, 9);
        check(true, "SAE", 8, 1);
        check(false, "EAP", 1);
        check(false, "OWE", 18);
        check(unmodified, "PSK", 2, 8, 8, 9, 9);
        check(unmodified, "PSK", 8, 9, 2, 9, 8);
        check(true, "FT/PSK", 4, 9);
        check(true, "PSK-SHA256", 6, 8);
        String separate = scan(rsn(2), rsn(8));
        if (!separate.contains("PSK") || !separate.contains("SAE")) {
            throw new AssertionError("Do not mix independent IEs: " + separate);
        }
        System.out.println("RSN cases: 15");
    }
}
''')
    run(jdk / 'javac', '-d', root, *src.rglob('*.java'),
        overlay / wifi / 'util/InformationElementUtil.java',
        base / wifi / 'ByteBufferReader.java',
        base / wifi / 'hotspot2/anqp/Constants.java',
        base / 'frameworks/base/core/java/com/android/internal/annotations/VisibleForTesting.java')
    run(jdk / 'java', '-cp', root, '-Droc.product=roc_os_release_candidate', 'WifiFixture', 'false')
    run(jdk / 'java', '-cp', root, '-Droc.product=other_product', 'WifiFixture', 'true')

    # Run the real Makefile fragment, including the BSP android.config and
    # a seeded hostapd global, before any Android-only build rules.
    subpath = Path('external/wpa_supplicant_8/wpa_supplicant')
    make = (overlay / subpath / 'Android.mk').read_text()
    fragment, end = make.split('ifdef CONFIG_DPP', 1)
    assert end and fragment.count('ifdef CONFIG_SAE') == 1
    fixture = root / 'make-fixture'
    fixture.write_text('my-dir = ' + str(base / subpath) + '\n' + fragment
                       + '\nfixture:\n\t@echo "$(filter -DCONFIG_SAE,$(L_CFLAGS))'
                       + '|$(filter src/common/sae.c,$(OBJS))"\n')
    retail = subprocess.check_output(['make', '-j1', '-sf', fixture, 'fixture',
                                     'TARGET_PRODUCT=roc_os_release_candidate', 'CONFIG_SAE=y'], text=True)
    other = subprocess.check_output(['make', '-j1', '-sf', fixture, 'fixture',
                                    'TARGET_PRODUCT=other_product', 'CONFIG_SAE=y'], text=True)
    assert retail.strip() == '|', retail
    assert other.strip() == '-DCONFIG_SAE|src/common/sae.c', other
    mesh = subprocess.run(['make', '-j1', '-sf', fixture, 'fixture',
                           'TARGET_PRODUCT=roc_os_release_candidate', 'CONFIG_MESH=y'],
                          text=True, capture_output=True)
    assert mesh.returncode != 0 and 'cannot use mesh' in mesh.stderr
    print('Supplicant build gates: 3')

    from feedback_android import provisioning_classpath
    provisioning = repo / receiver
    run(jdk / 'javac', '-source', '8', '-target', '8', '-cp',
        provisioning_classpath(), '-d', root,
        provisioning, provisioning.with_name('ProvisionPolicy.java'))
    print('Provisioning receiver: Android 10 platform API compilation passed')

    home = overlay / ('packages/apps/PermissionController/src/com/android/packageinstaller/'
                      'role/model/HomeRoleBehavior.java')
    body = home.read_text().split('public String getFallbackHolder(', 1)[1].split(
        '\n    @Override', 1)[0].strip()
    body = body.replace('@NonNull ', '')
    home_fixture = source('HomeFixture.java', r'''
import java.util.List;
import android.os.Build;
class ActivityInfo {
    String packageName;
    boolean exported = true;
    ApplicationInfo applicationInfo = new ApplicationInfo();
}
class ApplicationInfo {
    static final int FLAG_SYSTEM = 1;
    int flags = FLAG_SYSTEM;
}
class ResolveInfo {
    ActivityInfo activityInfo = new ActivityInfo();
    int priority;
    ResolveInfo(String pkg, int priority) {
        activityInfo.packageName = pkg;
        this.priority = priority;
    }
}
class Intent {}
class PackageManager {
    static final int MATCH_DEFAULT_ONLY = 1, MATCH_DIRECT_BOOT_AWARE = 2,
            MATCH_DIRECT_BOOT_UNAWARE = 4;
    List<ResolveInfo> infos;
    List<ResolveInfo> queryIntentActivities(Intent intent, int flags) { return infos; }
}
class Context {
    PackageManager manager = new PackageManager();
    PackageManager getPackageManager() { return manager; }
}
class RequiredComponent {
    RequiredComponent getIntentFilterData() { return this; }
    Intent createIntent() { return new Intent(); }
}
class Role {
    List<RequiredComponent> getRequiredComponents() { return List.of(new RequiredComponent()); }
}
public class HomeFixture {
    boolean isSettingsApplication(ApplicationInfo app, Context context) { return false; }
    public String getFallbackHolder(''' + body + r'''
    static void check(String expected, ResolveInfo... candidates) {
        Context context = new Context();
        context.manager.infos = List.of(candidates);
        String resolved = new HomeFixture().getFallbackHolder(new Role(), context);
        if (!java.util.Objects.equals(expected, resolved)) throw new AssertionError(resolved);
    }
    public static void main(String[] args) {
        boolean roc = Boolean.parseBoolean(args[0]);
        ResolveInfo bundled = new ResolveInfo("com.overdevs.at4k", 0);
        ResolveInfo fallback = new ResolveInfo("fallback", 10);
        check(roc ? "com.overdevs.at4k" : "fallback", fallback, bundled);
        check("fallback", fallback);
        bundled.activityInfo.applicationInfo.flags = 0;
        check("fallback", bundled, fallback);
        bundled.activityInfo.applicationInfo.flags = ApplicationInfo.FLAG_SYSTEM;
        bundled.activityInfo.exported = false;
        check("fallback", bundled, fallback);
        check(null);
        check(null, fallback, new ResolveInfo("tie", 10));
        System.out.println("HOME fallback cases: 6");
    }
}
''')
    run(jdk / 'javac', '-cp', root, '-d', root, home_fixture)
    run(jdk / 'java', '-cp', root, '-Droc.product=roc_os_release_candidate', 'HomeFixture', 'true')
    run(jdk / 'java', '-cp', root, '-Droc.product=other_product', 'HomeFixture', 'false')


    # Exercise the production coordinator and its real commit/retry code. Only
    # Android service calls are substituted. Compile the complete app above too.
    receiver_text = provisioning.read_text()
    once = receiver_text[receiver_text.index(' private static void usbDefault('):
                         receiver_text.index(' private static void navigation(')]
    configure = receiver_text[receiver_text.index(' private static void configure('):]
    coordinator = source('SetupFixture.java', r'''
import com.roc.os.provisioning.ProvisionPolicy;
import java.util.HashSet;
import java.util.Set;

class SharedPreferences {
    Set<String> done = new HashSet<>();
    String key;
    String failCommit;
    boolean getBoolean(String k, boolean def) { return done.contains(k); }
    SharedPreferences edit() { return this; }
    SharedPreferences putBoolean(String k, boolean b) { key = k; return this; }
    boolean commit() { return !key.equals(failCommit) && (done.add(key) || done.contains(key)); }
}
class SystemClock {
    static int waits;
    static void sleep(long ms) {
        if (ms != 50 || ++waits > 20) throw new AssertionError("Unbounded wait");
    }
}
class UsbManager {
    static final long FUNCTION_NONE = 0, FUNCTION_MTP = 4;
    final Context owner;
    long selected;
    int delay = 1;
    boolean pending;
    UsbManager(Context owner) { this.owner = owner; }
    long getScreenUnlockedFunctions() {
        if (pending && SystemClock.waits >= delay) {
            selected = FUNCTION_MTP;
            pending = false;
        }
        return selected;
    }
    void setScreenUnlockedFunctions(long value) {
        if (value != FUNCTION_MTP || selected != FUNCTION_NONE) throw new AssertionError();
        owner.apply("usb");
        pending = true;
    }
}
class Context {
    static final int MODE_PRIVATE = 0;
    SharedPreferences state = new SharedPreferences();
    UsbManager usb = new UsbManager(this);
    UsbManager getSystemService(Class<UsbManager> kind) { return usb; }
    boolean legacy;
    Set<String> touched = new HashSet<>();
    String fail;
    SharedPreferences getSharedPreferences(String name, int mode) { return state; }
    Context getContentResolver() { return this; }
    void apply(String action) {
        if (!touched.add(action)) throw new AssertionError("Repeated write: " + action);
        if (action.equals(fail)) throw new IllegalStateException(action);
    }
}
class Settings {
    static class Global {
        static final String DEVICE_PROVISIONED = "provision";
        static int getInt(Context c, String key, int value) { return c.legacy ? 1 : value; }
    }
    static class Secure { static final String USER_SETUP_COMPLETE = "setup"; }
}
class Log {
    static void w(String t, String m, Exception e) {}
    static void i(String t, String m) {}
}
public class SetupFixture {
    static final String TAG = "test";
    static void secure(Context c, String key, String value) { c.apply(key); }
    static void global(Context c, String key, String value) { c.apply(key); }
    static void navigation(Context c) { c.apply("nav"); }
    static void home(Context c) { c.apply("home"); }
    static void keyboard(Context c) { c.apply("ime"); }
    static void networkDefaults(Context c) { c.apply("network"); }
    static void names(Context c) { c.apply("names"); }
    static void launcherEntries(Context c) { c.apply("desktop"); }
    static void publishWallpapers(Context c) { c.apply("wallpaper"); }
    static void check(boolean ok) { if (!ok) throw new AssertionError(); }
    static void boot(Context c, String fail, String... expect) {
        SystemClock.waits = 0;
        c.fail = fail;
        c.touched.clear();
        configure(c);
        if (!c.touched.equals(Set.of(expect))) throw new AssertionError(c.touched.toString());
    }
    public static void main(String[] args) {
        check(ProvisionPolicy.supported("rgsp","rg34xxsp","2",0));
        check(!ProvisionPolicy.supported("rgsp","rg34xxsp","2",10));
        check(!ProvisionPolicy.supported("rgsp","other","2",0));
        check(!ProvisionPolicy.supported("rgsp","rg34xxsp","1",0));
        check(!ProvisionPolicy.supported("other","rg34xxsp","2",0));
        check(ProvisionPolicy.addComponent("reader:nav;123","nav").equals("reader:nav;123"));
        check(ProvisionPolicy.addComponent("reader","nav").equals("reader:nav"));
        check(ProvisionPolicy.defaultKeyboardList("extra;2:com.android.inputmethod.latin/.LatinIME",
                "ime").equals("extra;2:ime"));
        check(!ProvisionPolicy.reservedName("My controller"));
        Context c = new Context();
        c.usb.delay = 3;
        boot(c, null, "nav","home","ime","network","usb","names","desktop","wallpaper","provision","setup");
        check(SystemClock.waits == 3 && c.usb.selected == UsbManager.FUNCTION_MTP);
        check(c.state.done.contains("complete"));
        c.usb.selected = UsbManager.FUNCTION_NONE;
        boot(c, null);
        check(c.usb.selected == UsbManager.FUNCTION_NONE);
        c = new Context();
        c.legacy = true;
        boot(c, null);
        c = new Context();
        c.state.done.add("navigation_default_v1");
        c.state.done.add("home_default_v1");
        boot(c, null, "ime","network","usb","names","desktop","wallpaper","provision","setup");
        for (String fail : new String[]{"nav","home","ime","network","usb","names","desktop","wallpaper"}) {
            c = new Context();
            boolean required = Set.of("nav","home","ime").contains(fail);
            if (fail.equals("home")) boot(c, fail, "nav","home","ime","network","usb","names","wallpaper");
            else if (required) boot(c, fail, "nav","home","ime","network","usb","names","desktop","wallpaper");
            else boot(c, fail, "nav","home","ime","network","usb","names","desktop","wallpaper","provision","setup");
            check(!c.state.done.contains("complete"));
            if (fail.equals("home")) boot(c, null, "home","desktop","provision","setup");
            else if (required) boot(c, null, fail,"provision","setup");
            else boot(c, null, fail);
            check(c.state.done.contains("complete"));
            boot(c, null);
        }
        c = new Context();
        c.state.failCommit = "network_default_v1";
        boot(c, null, "nav","home","ime","network","usb","names","desktop","wallpaper","provision","setup");
        check(!c.state.done.contains("complete"));
        c.state.failCommit = null;
        boot(c, null, "network");
        check(c.state.done.contains("complete"));
        c = new Context();
        c.usb.selected = 16;
        boot(c, null, "nav","home","ime","network","names","desktop","wallpaper","provision","setup");
        check(c.usb.selected == 16 && c.state.done.contains("complete"));
        c = new Context();
        c.usb.delay = 21;
        boot(c, null, "nav","home","ime","network","usb","names","desktop","wallpaper","provision","setup");
        check(SystemClock.waits == 20 && !c.state.done.contains("usb_mtp_default_v1"));
        c.usb = new UsbManager(c);
        boot(c, null, "usb");
        check(c.state.done.contains("complete"));
        c = new Context();
        c.usb = null;
        boot(c, null, "nav","home","ime","network","names","desktop","wallpaper","provision","setup");
        check(!c.state.done.contains("complete"));
        c.usb = new UsbManager(c);
        boot(c, null, "usb");
        check(c.state.done.contains("complete"));
        System.out.println("Provisioning policy checks: 9; boot simulations: 35");
    }
''' + once + configure)
    run(jdk / 'javac', '-cp', root, '-d', root, coordinator)
    run(jdk / 'java', '-cp', root, 'SetupFixture')
    run(sys.executable, '-B', Path(__file__).with_name('test_feedback_boot_readout.py'))
    return dict(rsn=30, supplicant=3, home=12, provisioning_policy=9,
                provisioning_boots=35, inputs=input_regressions(repo, jdk, root),
                boot_readout_fixtures=True, android29_compile=True, physical_verified=False)
