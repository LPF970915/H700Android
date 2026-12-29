package com.roc.offlinecheck;

import java.util.HashSet;
import java.util.Set;

/** Count distinct presentation times, including timestamp zero. */
final class FrameAudit {
    static final int COUNT = 121;
    private final Set<Long> sent = new HashSet<>();
    private final Set<Long> queued = new HashSet<>();
    private final Set<Long> drawn = new HashSet<>();
    private int duplicates;
    private boolean eos;

    private void mark(Set<Long> set, long time) {
        if (!set.add(time)) duplicates++;
    }

    synchronized void submit(long time) { mark(sent, time); }
    synchronized void queue(long time) { mark(queued, time); }
    synchronized void render(long time) { mark(drawn, time); }
    synchronized void finish() { eos = true; }
    synchronized int progress() { return queued.size(); }

    synchronized boolean complete() {
        return eos && duplicates == 0 && sent.size() == COUNT
                && sent.equals(queued) && queued.equals(drawn);
    }

    synchronized String status() {
        return "IN " + sent.size() + "  OUT " + queued.size() + "  SURFACE " + drawn.size()
                + "  EOS " + (eos ? "✓" : "–") + (duplicates > 0 ? "  DUP " + duplicates : "");
    }
}
