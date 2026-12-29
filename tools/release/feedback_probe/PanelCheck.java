package com.roc.offlinecheck;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.view.View;

final class PanelCheck extends View {
    private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
    private static final int[] MARKERS = {0xff28d4b0, 0xffffb644, 0xff78a3ff, 0xffff8080};
    private static final String[] LABELS = {"1 左上 TL", "2 右上 TR", "3 左下 BL", "4 右下 BR"};

    PanelCheck(Context context) { super(context); }

    @Override protected void onDraw(Canvas canvas) {
        int w = getWidth(), h = getHeight();
        float cx = w / 2f, cy = h / 2f, unit = Math.min(w, h) / 12f;
        if (unit < 1) return;
        canvas.drawColor(0xff0a1525);
        pen.setStyle(Paint.Style.STROKE);
        pen.setStrokeWidth(1f);
        pen.setColor(0xff406581);
        for (float i = 0; i <= cx; i += unit) {
            canvas.drawLine(cx + i, 0, cx + i, h, pen);
            canvas.drawLine(cx - i, 0, cx - i, h, pen);
        }
        for (float i = 0; i <= cy; i += unit) {
            canvas.drawLine(0, cy + i, w, cy + i, pen);
            canvas.drawLine(0, cy - i, w, cy - i, pen);
        }
        pen.setColor(Color.WHITE);
        pen.setStrokeWidth(2);
        canvas.drawRect(1, 1, w - 1, h - 1, pen);
        canvas.drawCircle(cx, cy, unit * 3, pen);
        pen.setStyle(Paint.Style.FILL);
        pen.setTextAlign(Paint.Align.CENTER);
        pen.setTextSize(unit * 0.56f);
        canvas.drawText("↑ TOP", cx, unit * 1.1f, pen);
        canvas.drawText(w + " × " + h, cx, cy - unit * .1f, pen);
        pen.setTextSize(unit * .38f);
        canvas.drawText("检查四角和圆形", cx, cy + unit * .68f, pen);
        canvas.drawText("B  返回 · Back", cx, h - unit * .5f, pen);
        for (int i = 0; i < 4; i++) {
            float x = (i % 2 == 0) ? unit * .25f : w - unit * 3.25f;
            float y = i < 2 ? unit * .25f : h - unit * 1.25f;
            pen.setColor(MARKERS[i]);
            canvas.drawRoundRect(new RectF(x, y, x + unit * 3, y + unit), 5, 5, pen);
            pen.setColor(0xff0a1525);
            canvas.drawText(LABELS[i], x + unit * 1.5f, y + unit * .64f, pen);
        }
    }
}
