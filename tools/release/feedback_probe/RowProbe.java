// SPDX-License-Identifier: Apache-2.0
package com.roc.offlinecheck;

/** A line discontinuity here is evidence in the sampled buffer only. */
final class RowProbe {
    static final int PAPER = 0xff203652;
    static final int STRIPE = 0xff6ce5ce;
    int frames, blackFrames, blackPixels, splitFrames, invalidFrames;

    // Use a small tolerance for conversion between display colour spaces.
    private static boolean near(int actual, int expected) {
        for (int shift = 0; shift <= 16; shift += 8) {
            int delta = ((actual >>> shift) & 255) - ((expected >>> shift) & 255);
            if (Math.abs(delta) > 5) return false;
        }
        return true;
    }

    void record(int[] pixels, int width, boolean stripes) {
        if (width < 2 || pixels.length < width * 2 || pixels.length % width != 0)
            throw new IllegalArgumentException();
        int black = 0, bars = 0;
        boolean split = false, invalid = false;
        for (int i = 0; i < pixels.length; i++) {
            int color = pixels[i];
            if ((color & 0xffffff) == 0) black++;
            if (!stripes) continue;
            boolean bar = near(color, STRIPE);
            if (!bar && !near(color, PAPER)) invalid = true;
            if (i < width) {
                if (bar) bars++;
            } else if (bar != near(pixels[i % width], STRIPE)) {
                split = true;
            }
        }
        frames++;
        if (black != 0) blackFrames++;
        blackPixels += black;
        if (stripes && (invalid || bars == 0 || bars == width)) invalidFrames++;
        else if (split) splitFrames++;
    }

    String summary() {
        return "samples=" + frames + " blackFrames=" + blackFrames
                + " blackPixels=" + blackPixels + " split=" + splitFrames
                + " invalid=" + invalidFrames;
    }
}
