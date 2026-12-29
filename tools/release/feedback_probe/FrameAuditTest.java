package com.roc.offlinecheck;

public final class FrameAuditTest {
    private static void expect(boolean condition) {
        if (!condition) throw new AssertionError();
    }
    public static void main(String[] args) {
        FrameAudit ok = new FrameAudit(), mismatch = new FrameAudit();
        expect(!ok.complete());
        for (int i = 0; i < 121; i++) {
            long t = i * 33333L;
            ok.submit(t); ok.queue(t);
            if (i < 120) ok.render(t);
            mismatch.submit(t); mismatch.queue(t); mismatch.render(t + 1);
        }
        expect(ok.progress() == 121);
        mismatch.finish();
        expect(!mismatch.complete());
        ok.finish();
        expect(!ok.complete());
        ok.render(120 * 33333L);
        expect(ok.complete());
        ok.render(0);
        expect(!ok.complete() && ok.status().contains("DUP 1"));
        System.out.println("Presentation timestamps, missing, duplicate and delayed callbacks passed");
    }
}
