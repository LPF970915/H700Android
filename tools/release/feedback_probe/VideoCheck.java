package com.roc.offlinecheck;

import android.content.res.AssetFileDescriptor;
import android.content.res.AssetManager;
import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.Surface;
import java.nio.ByteBuffer;

/** One bounded, cancellable real-time decode. Never claim output solely from codec registration. */
final class VideoCheck {
    static final String[] FILES = {"avc.mp4", "hevc.mp4", "vp9.webm"};
    static final String[] MIME = {"video/avc", "video/hevc", "video/x-vnd.on2.vp9"};
    static final String[] CEDAR = {"avc", "hevc", "vp9"};
    static final String[] GOOGLE = {"h264", "hevc", "vp9"};
    interface Update { void show(String message); }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final FrameAudit frames = new FrameAudit();
    private volatile boolean stopped;
    private String selected = "";

    void cancel() { stopped = true; }

    private void display(Update callback, String state) {
        final String line = selected + "\n" + frames.status() + "\n" + state;
        main.post(() -> { if (!stopped) callback.show(line); });
    }

    void decode(AssetManager assets, Surface screen, int kind, int mode, Update callback) {
        MediaExtractor extractor = new MediaExtractor();
        MediaCodec codec = null;
        boolean running = false;
        try (AssetFileDescriptor fd = assets.openFd(FILES[kind])) {
            if (stopped) return;
            extractor.setDataSource(fd.getFileDescriptor(), fd.getStartOffset(), fd.getLength());
            if (extractor.getTrackCount() != 1) throw new IllegalArgumentException("tracks");
            MediaFormat format = extractor.getTrackFormat(0);
            String mime = MIME[kind];
            if (!mime.equals(format.getString(MediaFormat.KEY_MIME))
                    || format.getInteger(MediaFormat.KEY_WIDTH) != 640
                    || format.getInteger(MediaFormat.KEY_HEIGHT) != 360) {
                throw new IllegalArgumentException("format");
            }
            extractor.selectTrack(0);
            if (mode == 0) {
                codec = MediaCodec.createDecoderByType(mime);
            } else {
                String name = mode == 1 ? "OMX.allwinner.video.decoder." + CEDAR[kind]
                        : "OMX.google." + GOOGLE[kind] + ".decoder";
                selected = name;
                codec = MediaCodec.createByCodecName(name);
            }
            selected = codec.getName() + (codec.getCodecInfo().isSoftwareOnly() ? " · SW" :
                    codec.getCodecInfo().isHardwareAccelerated() ? " · HW*" : "");
            if (stopped || !screen.isValid()) return;
            codec.configure(format, screen, null, 0);
            codec.setOnFrameRenderedListener((c, pts, nanos) -> frames.render(pts), main);
            codec.start();
            running = true;
            display(callback, "解码中 · Decoding");
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            boolean doneIn = false, doneOut = false;
            long start = SystemClock.elapsedRealtime(), base = 0;
            while (!stopped && screen.isValid() && !doneOut) {
                if (SystemClock.elapsedRealtime() - start > 18000) {
                    display(callback, "超时 · Timeout");
                    return;
                }
                int input = doneIn ? -1 : codec.dequeueInputBuffer(5000);
                if (input >= 0) {
                    ByteBuffer buf = codec.getInputBuffer(input);
                    int n = extractor.readSampleData(buf, 0);
                    if (n < 0) {
                        codec.queueInputBuffer(input, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                        doneIn = true;
                    } else {
                        long pts = extractor.getSampleTime();
                        codec.queueInputBuffer(input, 0, n, pts, 0);
                        frames.submit(pts);
                        extractor.advance();
                    }
                }
                int output = codec.dequeueOutputBuffer(info, 5000);
                if (output >= 0) {
                    boolean render = info.size > 0 && (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0;
                    if (render) {
                        if (base == 0) base = System.nanoTime();
                        frames.queue(info.presentationTimeUs);
                        long when = base + info.presentationTimeUs * 1000;
                        while (!stopped && when - System.nanoTime() > 20000000L
                                && SystemClock.elapsedRealtime() - start < 18000) Thread.sleep(4);
                        if (stopped) return;
                        codec.releaseOutputBuffer(output, when);
                        if (frames.progress() % 15 == 0) display(callback, "解码中 · Decoding");
                    } else {
                        codec.releaseOutputBuffer(output, false);
                    }
                    doneOut = (info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
                }
            }
            if (stopped || !doneOut) return;
            frames.finish();
            long deadline = SystemClock.elapsedRealtime() + 1800;
            while (!stopped && !frames.complete() && SystemClock.elapsedRealtime() < deadline) Thread.sleep(20);
            display(callback, frames.complete() ? "121 帧回调齐全 · Check picture visually" :
                    "回调未齐 · Check counts and picture");
        } catch (Exception e) {
            String failure = e instanceof MediaCodec.CodecException
                    ? ((MediaCodec.CodecException) e).getDiagnosticInfo() : e.getClass().getSimpleName();
            display(callback, "未完成 · " + failure);
        } finally {
            if (codec != null) {
                if (running) try { codec.stop(); } catch (RuntimeException ignored) {}
                try { codec.release(); } catch (RuntimeException ignored) {}
            }
            extractor.release();
        }
    }
}
