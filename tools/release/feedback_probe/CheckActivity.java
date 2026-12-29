package com.roc.offlinecheck;

import android.app.Activity;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.os.Bundle;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.Locale;

public final class CheckActivity extends Activity {
    private static final int HOME = 0, VIDEO = 1, RUN = 2, GRID = 3, AUDIO = 4, WEB = 5, PAD = 6,
            MOTION = 7;
    private static final int MATCH = ViewGroup.LayoutParams.MATCH_PARENT;
    private static final int WRAP = ViewGroup.LayoutParams.WRAP_CONTENT;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private int page, lastHome, lastVideo;
    private LinearLayout column;
    private WebView web;
    private TextView keys;
    private AudioDeviceCallback audioEvents;
    private VideoCheck video;
    private WindowSamples samples;
    private AudioManager audio;

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        audio = getSystemService(AudioManager.class);
        String check = saved == null ? getIntent().getStringExtra("localPanel") : null;
        if ("bars".equals(check)) bars();
        else if ("web".equals(check)) browser();
        else home();
    }

    @Override public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus) getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    private void closePage() {
        stopSamples();
        if (video != null) { video.cancel(); video = null; }
        if (audioEvents != null) { audio.unregisterAudioDeviceCallback(audioEvents); audioEvents = null; }
        if (web != null) {
            if (web.getParent() instanceof ViewGroup) ((ViewGroup) web.getParent()).removeView(web);
            web.destroy();
            web = null;
        }
        keys = null;
        column = null;
    }

    private void open(int id, boolean scroll, String title) {
        closePage();
        page = id;
        column = new LinearLayout(this);
        column.setBackgroundColor(0xff0c1826);
        column.setOrientation(LinearLayout.VERTICAL);
        int inset = Math.max(6, getResources().getDisplayMetrics().widthPixels / 36);
        column.setPadding(inset, inset / 2, inset, inset / 2);
        if (scroll) {
            ScrollView outer = new ScrollView(this);
            outer.setFillViewport(true);
            outer.addView(column, MATCH, WRAP);
            setContentView(outer);
        } else setContentView(column);
        TextView heading = label(title, 18);
        heading.setTextColor(0xff6ce5ce);
    }

    private TextView label(String text, int size) {
        TextView view = new TextView(this);
        view.setTextSize(size);
        view.setTextColor(Color.WHITE);
        view.setText(text);
        view.setPadding(4, 5, 4, 6);
        column.addView(view, MATCH, WRAP);
        return view;
    }

    private Button choice(String title, Runnable action) {
        Button b = new Button(this);
        b.setAllCaps(false);
        b.setText(title);
        b.setTextSize(15);
        b.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        b.setOnClickListener(view -> action.run());
        b.setOnFocusChangeListener((view, focused) -> highlight(b, focused));
        highlight(b, false);
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(MATCH, WRAP);
        size.topMargin = 5;
        column.addView(b, size);
        return b;
    }

    private void highlight(Button b, boolean focused) {
        b.setBackgroundColor(focused ? 0xff6ce5ce : 0xff203652);
        b.setTextColor(focused ? 0xff0c1826 : Color.WHITE);
        b.setPadding(14, 6, 8, 6);
    }

    private void home() {
        open(HOME, true, "ROC  /  离线验机 · Offline check");
        label("↑ ↓ 选择    A 进入    B 返回    ·    无需联网", 13);
        String[] names = {"01   屏幕 · Display", "02   按键与摇杆 · Gamepad", "03   视频解码 · Video",
                "04   内嵌网页 · WebView", "05   音频输出与蓝牙声明 · Outputs",
                "06   移动竖条 · Motion"};
        for (int i = 0; i < names.length; i++) {
            final int slot = i;
            Button button = choice(names[i], () -> {
                lastHome = slot;
                switch (slot) {
                    case 0:
                        closePage();
                        page = GRID;
                        setContentView(new PanelCheck(this));
                        break;
                    case 1:
                        open(PAD, true, "手柄 · Gamepad     B 返回");
                        keys = label("按键或推动摇杆 · Press a key or move a stick", 16);
                        break;
                    case 2: modes(); break;
                    case 3: browser(); break;
                    case 4: outputs(); break;
                    case 5: bars(); break;
                }
            });
            if (slot == lastHome) button.requestFocus();
        }
    }

    private void modes() {
        open(VIDEO, true, "视频 · 640×360  30 fps  121 帧     B 返回");
        label("先测默认选择，再对照指定组件。HW* 仅为系统声明，请同时观察画面。", 13);
        String[] types = {"H.264", "HEVC", "VP9"};
        String[] modes = {"默认 · MIME", "指定 · Allwinner", "对照 · Google"};
        for (int i = 0; i < 9; i++) {
            final int index = i;
            Button b = choice(types[i / 3] + "    " + modes[i % 3], () -> {
                lastVideo = index;
                play(index / 3, index % 3, types[index / 3] + "    " + modes[index % 3]);
            });
            if (lastVideo == i) b.requestFocus();
        }
    }

    private void play(int kind, int mode, String title) {
        open(RUN, false, title + "    B 返回");
        final TextView status = label("打开解码器 · Opening…\n\n", 13);
        final VideoCheck task = new VideoCheck();
        video = task;
        SurfaceView surface = new SurfaceView(this) {
            @Override protected void onMeasure(int w, int h) {
                int width = Math.min(MeasureSpec.getSize(w), MeasureSpec.getSize(h) * 16 / 9);
                setMeasuredDimension(width, width * 9 / 16);
            }
        };
        surface.getHolder().setFixedSize(640, 360);
        surface.getHolder().addCallback(new SurfaceHolder.Callback() {
            @Override public void surfaceCreated(SurfaceHolder holder) {
                if (task == video) worker.execute(() ->
                        task.decode(getAssets(), holder.getSurface(), kind, mode, status::setText));
            }
            @Override public void surfaceDestroyed(SurfaceHolder holder) { task.cancel(); }
            @Override public void surfaceChanged(SurfaceHolder h, int format, int w, int height) {}
        });
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(MATCH, 0, 1);
        size.gravity = Gravity.CENTER_HORIZONTAL;
        column.addView(surface, size);
    }

    private void stopSamples() {
        if (samples != null) { samples.stop(); samples = null; }
    }

    private void bars() {
        open(MOTION, false, "移动竖条 · Motion     B 返回");
        TextView status = label("观察竖条上下是否对齐 · 约 10 秒", 13);
        WindowSamples.Bars view = new WindowSamples.Bars(this);
        column.addView(view, new LinearLayout.LayoutParams(MATCH, 0, 1));
        samples = new WindowSamples(getWindow(), view, status);
    }

    private void browser() {
        open(WEB, false, "WebView    B 返回");
        TextView result = label("正在检查 · Checking…", 13);
        try {
            web = new WebView(this);
            PackageInfo p = WebView.getCurrentWebViewPackage();
            String version = p == null ? "Unknown provider" : p.packageName + "  " + p.versionName;
            result.setText(version);
            web.getSettings().setBlockNetworkLoads(true);
            web.getSettings().setAllowFileAccess(false);
            web.getSettings().setAllowContentAccess(false);
            web.getSettings().setJavaScriptEnabled(true);
            web.setWebViewClient(new WebViewClient() {
                @Override public void onPageFinished(WebView v, String url) {
                    if (v == web) v.evaluateJavascript("document.getElementById('probe').textContent",
                            text -> {
                                if (v != web) return;
                                boolean ok = "\"42\"".equals(text);
                                result.setText(version + "\nDOM + JS  "
                                        + (ok ? "通过 · OK" : "未通过 · Failed"));
                                if (ok && samples == null && !isFinishing())
                                    samples = new WindowSamples(getWindow(), v, result);
                            });
                }
                @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                    if (v == web) {
                        stopSamples();
                        ((ViewGroup) v.getParent()).removeView(v);
                        web = null;
                        v.destroy();
                        result.setText(version + "\n渲染进程退出 · Renderer exited");
                    }
                    return true;
                }
            });
            column.addView(web, new LinearLayout.LayoutParams(MATCH, 0, 1));
            String html = "<meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
                    + "<body style='background:#203652;color:white;font:18px sans-serif;padding:1em'>"
                    + "<p>中文 · Кириллица · Latin</p><p>6 × 7 = <b id='probe'>?</b></p>"
                    + "<script>document.getElementById('probe').textContent=6*7</script>";
            web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
        } catch (RuntimeException | LinkageError error) {
            result.setText("未完成 · " + error.getClass().getSimpleName());
        }
    }

    private static String outputType(int type) {
        switch (type) {
            case AudioDeviceInfo.TYPE_BUILTIN_SPEAKER: return "扬声器 · Speaker";
            case AudioDeviceInfo.TYPE_HDMI: return "HDMI";
            case AudioDeviceInfo.TYPE_HDMI_ARC: return "HDMI ARC";
            case AudioDeviceInfo.TYPE_WIRED_HEADSET:
            case AudioDeviceInfo.TYPE_WIRED_HEADPHONES: return "有线耳机 · Wired";
            case AudioDeviceInfo.TYPE_BLUETOOTH_A2DP: return "Bluetooth A2DP";
            case AudioDeviceInfo.TYPE_BLUETOOTH_SCO: return "Bluetooth SCO";
            case AudioDeviceInfo.TYPE_USB_DEVICE:
            case AudioDeviceInfo.TYPE_USB_HEADSET: return "USB";
            default: return "Type " + type;
        }
    }

    private void outputs() {
        open(AUDIO, true, "系统列出的音频输出 · Outputs     B 返回");
        TextView panel = label("", 15);
        PackageManager pm = getPackageManager();
        Runnable refresh = () -> {
            if (page != AUDIO) return;
            StringBuilder types = new StringBuilder();
            for (AudioDeviceInfo d : audio.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
                types.append("• ").append(outputType(d.getType())).append("\n");
            }
            types.append("\n系统声明 · Features\nBluetooth ")
                    .append(pm.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH) ? "✓" : "–")
                    .append("    LE ").append(pm.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE) ? "✓" : "–");
            panel.setText(types);
        };
        audioEvents = new AudioDeviceCallback() {
            @Override public void onAudioDevicesAdded(AudioDeviceInfo[] devices) { refresh.run(); }
            @Override public void onAudioDevicesRemoved(AudioDeviceInfo[] devices) { refresh.run(); }
        };
        audio.registerAudioDeviceCallback(audioEvents, null);
        refresh.run();
        label("插拔时观察列表变化。请另行确认实际出声、配对和重连。", 13);
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        int code = event.getKeyCode();
        if (code == KeyEvent.KEYCODE_BUTTON_B || code == KeyEvent.KEYCODE_BACK) {
            if (event.getAction() == KeyEvent.ACTION_UP && !event.isCanceled()) onBackPressed();
            return true;
        }
        if (page == PAD && keys != null) {
            keys.setText(KeyEvent.keyCodeToString(code) + "  " + (event.getAction() == KeyEvent.ACTION_DOWN
                    ? "按下 · Down" : "松开 · Up"));
            if (code != KeyEvent.KEYCODE_VOLUME_UP && code != KeyEvent.KEYCODE_VOLUME_DOWN) return true;
        }
        if (code == KeyEvent.KEYCODE_BUTTON_A && getCurrentFocus() instanceof Button) {
            if (event.getAction() == KeyEvent.ACTION_UP && !event.isCanceled()) getCurrentFocus().performClick();
            return true;
        }
        return super.dispatchKeyEvent(event);
    }

    @Override public boolean onGenericMotionEvent(MotionEvent e) {
        if (page == PAD && keys != null && e.getAction() == MotionEvent.ACTION_MOVE) {
            StringBuilder values = new StringBuilder();
            for (int axis : new int[]{MotionEvent.AXIS_X, MotionEvent.AXIS_Y, MotionEvent.AXIS_Z,
                    MotionEvent.AXIS_RZ, MotionEvent.AXIS_RX, MotionEvent.AXIS_RY,
                    MotionEvent.AXIS_HAT_X, MotionEvent.AXIS_HAT_Y}) {
                values.append(String.format(Locale.ROOT, "%s   %+.3f\n",
                        MotionEvent.axisToString(axis), e.getAxisValue(axis)));
            }
            keys.setText(values);
            return true;
        }
        return super.onGenericMotionEvent(e);
    }

    @Override public void onBackPressed() {
        if (page == HOME) finish();
        else if (page == RUN) modes();
        else home();
    }

    @Override protected void onPause() {
        stopSamples();
        if (page == RUN) modes();
        super.onPause();
    }

    @Override protected void onDestroy() {
        closePage();
        worker.shutdownNow();
        super.onDestroy();
    }
}
