package com.example.thundersubtitles;
public final class JaTranslationQueueTest {
    static int checks=0;
    static void check(boolean value, String name) { if (!value) throw new AssertionError(name); checks++; }
    public static void main(String[] args) {
        JaTranslationQueue q=new JaTranslationQueue();
        check(JaTranslationQueue.normalize("私 は 学生 です").equals("私は学生です"), "Japanese token spacing");
        check(JaTranslationQueue.normalize("Open AI は 日本 語").equals("Open AI は 日本語"), "Preserve Latin spaces");
        q.begin(); q.offer("はい",false,0); check(q.dueAt(100)==-1,"Short partial");
        q.offer("今日は良い",false,100); check(q.dueAt(100)==450,"Stable delay");
        q.offer("今日は良い天気",false,400); q.offer("今日は良い天気です",false,700); q.offer("今日は良い天気ですね",false,900);
        check(q.dueAt(900)==900,"Bounded continuous speech");
        JaTranslationQueue.Request a=q.take(900); check(a!=null,"First ready");
        q.offer("今日は良い天気ですね本当",false,1000); check(q.take(1000)==null,"One in flight");
        check(q.complete(a,true,1020),"Provisional same-utterance prefix");
        check(q.dueAt(1020)==1400,"Paced updates");
        JaTranslationQueue.Request b=q.take(1400);
        q.offer("今日は良い天気でした",true,1450); check(q.take(1450)==null,"Final waits for in-flight request");
        check(!q.complete(b,true,1460),"Revised final does not render stale prefix");
        JaTranslationQueue.Request c=q.take(1460); check(c!=null&&c.text.equals("今日は良い天気でした"),"Final priority");
        check(q.complete(c,true,1490)&&q.take(1500)==null,"Final exact, no duplicate");
        q.begin(); q.offer("今日は良い天気でした",true,1600);
        JaTranslationQueue.Request d=q.take(1600); check(d!=null,"Same text in new utterance");
        q.begin(); q.offer("別の文章です",true,1610);
        check(!q.complete(d,true,1620),"Old utterance ignored");
        JaTranslationQueue.Request e=q.take(1620); check(e!=null,"New utterance receives result");
        check(!q.complete(e,false,1630),"Failure no display");
        JaTranslationQueue.Request f=q.take(1630); check(f!=null,"Final retry");
        check(!q.complete(f,false,1640)&&q.dueAt(1641)==-1,"Retry bounded");
        q.begin(); q.offer("はい",true,2000); JaTranslationQueue.Request g=q.take(2000);
        check(g!=null,"Short final still translates"); q.stop(); check(!q.complete(g,true,2100),"Stop rejects callbacks");
        System.out.println("JA_QUEUE_TESTS_PASSED="+checks);
    }
}
