// SPDX-License-Identifier: Apache-2.0
package com.roc.offlinecheck;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Rect;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.PixelCopy;
import android.view.View;
import android.view.Window;
import android.widget.TextView;

/** Sample only this application's own test view. No images are retained. */
final class WindowSamples implements Runnable {
    static final class Bars extends View {
        private final Paint paint = new Paint();
        private long first = -1;
        boolean moving = true;

        Bars(Context context) {
            super(context);
            paint.setColor(RowProbe.STRIPE);
        }

        @Override protected void onDraw(Canvas canvas) {
            canvas.drawColor(RowProbe.PAPER);
            long now = getDrawingTime();
            if (first < 0) first = now;
            int pitch = Math.max(16, getWidth() / 5);
            int left = (int) (((now - first) * pitch / 800) % pitch) - pitch;
            for (; left < getWidth(); left += pitch)
                canvas.drawRect(left, 0, left + pitch / 4, getHeight(), paint);
            if (moving) postInvalidateOnAnimation();
        }
    }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final Window window;
    private final View source;
    private final TextView status;
    private final RowProbe audit = new RowProbe();
    private final boolean motion;
    private boolean closed;
    private int errors;
    private Bitmap frame;
    private int[] pixels;
    private Rect area;

    WindowSamples(Window window, View source, TextView status) {
        this.window = window;
        this.source = source;
        this.status = status;
        motion = source instanceof Bars;
        source.setKeepScreenOn(true);
        main.postDelayed(this, 1000);
    }

    @Override public void run() {
        if (closed) return;
        if (!source.isAttachedToWindow() || !source.hasWindowFocus()) { stop(); return; }
        int[] point = new int[2];
        source.getLocationInWindow(point);
        // WebView contains text at the top. Only inspect its bottom background.
        int start = motion ? 3 : source.getHeight() * 4 / 5;
        Rect region = new Rect(point[0] + 3, point[1] + start,
                point[0] + source.getWidth() - 3, point[1] + source.getHeight() - 3);
        if (region.width() < 16 || region.height() < 8 || region.width() > 1280
                || region.height() > 1280 || (area != null && !region.equals(area))) {
            errors++;
            finish();
            return;
        }
        if (area == null) {
            area = region;
            frame = Bitmap.createBitmap(area.width(), area.height(), Bitmap.Config.ARGB_8888);
            pixels = new int[area.width() * area.height()];
        }
        try {
            PixelCopy.request(window, new Rect(area), frame, code -> {
                if (closed) return;
                if (code == PixelCopy.SUCCESS) {
                    int width = area.width();
                    frame.getPixels(pixels, 0, width, 0, 0, width, area.height());
                    audit.record(pixels, width, motion);
                } else errors++;
                if (audit.frames + errors < 32) main.postDelayed(this, 240);
                else finish();
            }, main);
        } catch (IllegalArgumentException e) {
            errors++;
            finish();
        }
    }

    private void finish() {
        String tag = motion ? "bars" : "web";
        Log.i("RocScreenCheck", tag + " " + audit.summary() + " errors=" + errors
                + (area == null ? "" : " rect=" + area.toShortString()));
        String result = "窗口 " + audit.frames + "  含黑点 " + audit.blackFrames
                + (motion ? "  错位 " + audit.splitFrames + "  异常色 " + audit.invalidFrames : "")
                + "  失败 " + errors;
        if (motion) status.setText(result);
        else status.append("\n" + result);
        stop();
    }

    void stop() {
        closed = true;
        main.removeCallbacks(this);
        source.setKeepScreenOn(false);
        if (motion) ((Bars)source).moving = false;
        // A copy already in flight still owns the bitmap. Do not recycle it.
        pixels = null;
        frame = null;
    }
}
