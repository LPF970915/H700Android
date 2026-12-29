// SPDX-License-Identifier: Apache-2.0
package com.roc.offlinecheck;

import java.util.Arrays;

public final class RowProbeTest {
    private static void expect(boolean condition) {
        if (!condition) throw new AssertionError();
    }

    public static void main(String[] args) {
        RowProbe p = new RowProbe();
        int[] sample = new int[48 * 32];
        for (int i=0; i<sample.length; i++)
            sample[i] = (i % 16 < 4) ? RowProbe.STRIPE : RowProbe.PAPER;
        sample[51] += 2;
        p.record(sample, 48, true);
        expect(p.splitFrames == 0 && p.invalidFrames == 0);
        System.arraycopy(sample, 1, sample, 48*16, 48*16);
        p.record(sample, 48, true);
        expect(p.splitFrames == 1 && p.invalidFrames == 0);
        Arrays.fill(sample, RowProbe.PAPER);
        p.record(sample, 48, true);
        Arrays.fill(sample, 56, 68, 0xff000000);
        p.record(sample, 48, true);
        p.record(sample, 48, false);
        expect(p.frames == 5 && p.blackFrames == 2 && p.blackPixels == 24
                && p.splitFrames == 1 && p.invalidFrames == 2);
        System.out.println("Checked aligned, displaced, uniform and black-line samples");
    }
}
