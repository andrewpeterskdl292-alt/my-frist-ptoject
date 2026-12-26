package com.example.thundersubtitles;

/** Main-thread-only scheduling for Japanese provisional/final translation. */
public final class JaTranslationQueue {
    public static final long NO_TIMER = -1L;
    private static final long STABLE_MS = 350L, MAX_WAIT_MS = 850L, MIN_INTERVAL_MS = 500L;
    private long generation, nextId, changedAt, firstPendingAt = -1, lastStartedAt = -1;
    private boolean open, finalText;
    private String current = "", delivered = "";
    private int finalFailures;
    private Request inFlight;
    public static final class Request {
        public final long id, generation;
        public final String text;
        Request(long id, long generation, String text) { this.id=id; this.generation=generation; this.text=text; }
    }
    public boolean isOpen() { return open; }
    public void begin() { generation++; open=true; finalText=false; current=""; delivered=""; firstPendingAt=-1; finalFailures=0; }
    public void stop() { generation++; open=false; finalText=false; current=""; delivered=""; firstPendingAt=-1; inFlight=null; lastStartedAt=-1; }
    /** ASR token spacing is not Japanese writing. Preserve Latin word boundaries. */
    public static String normalize(String input) {
        if (input == null) return "";
        return input.trim().replaceAll("(?<=[ぁ-ヿ㐀-䶿一-鿿々ー])\\s+(?=[ぁ-ヿ㐀-䶿一-鿿々ー])", "");
    }
    public void offer(String raw, boolean isFinal, long now) {
        if (!open) begin();
        String text=normalize(raw);
        if (text.isEmpty()) return;
        if (!text.equals(current)) {
            current=text; changedAt=now; finalFailures=0;
            if (firstPendingAt<0) firstPendingAt=now;
        }
        if (isFinal) { finalText=true; open=false; if (firstPendingAt<0) firstPendingAt=now; }
        if (current.equals(delivered)) firstPendingAt=-1;
    }
    public long dueAt(long now) {
        if (inFlight!=null || current.isEmpty() || current.equals(delivered) || firstPendingAt<0) return NO_TIMER;
        if (finalText) return finalFailures>=2 ? NO_TIMER : now;
        String letters=current.replaceAll("\\s+", "");
        if (letters.codePointCount(0,letters.length())<4) return NO_TIMER;
        long deadline=Math.min(changedAt+STABLE_MS,firstPendingAt+MAX_WAIT_MS);
        // Rate limiting never creates an unbounded queue. A continuously changing phrase gets a bounded first attempt.
        if (lastStartedAt>=0) deadline=Math.max(deadline,lastStartedAt+MIN_INTERVAL_MS);
        return Math.max(now,deadline);
    }
    public Request take(long now) {
        long due=dueAt(now); if (due==NO_TIMER || due>now) return null;
        inFlight=new Request(++nextId,generation,current); firstPendingAt=-1; lastStartedAt=now;
        return inFlight;
    }
    /** Returns true only if this result still belongs to the current Japanese utterance. */
    public boolean complete(Request request, boolean success, long now) {
        if (inFlight==null || request.id!=inFlight.id) return false;
        inFlight=null;
        if (request.generation!=generation) return false;
        if (!success) {
            if (request.text.equals(current)) {
                if (finalText) { finalFailures++; if (finalFailures<2) firstPendingAt=now; }
                // Failed provisional is retried only after text changes or final arrives.
            }
            return false;
        }
        boolean exact=request.text.equals(current);
        if (exact) { delivered=current; firstPendingAt=-1; }
        // For speech still in progress, a prefix translation is provisional. A revised/final sentence requires exact text.
        return exact || (!finalText && current.startsWith(request.text));
    }
}
