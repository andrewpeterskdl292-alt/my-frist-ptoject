package com.example.thundersubtitles;
import org.json.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.text.Normalizer;
import java.io.*;
import java.util.*;
import java.util.regex.*;

final class NanoTokenizer {
    private final Map<String,Integer> vocab = new HashMap<>();
    private final Map<String,Integer> ranks = new HashMap<>();
    private final String[] reverse = new String[65536];
    private final String[] bytes = new String[256];
    private final int[] decodeByte = new int[512];
    private static final String WS = "\\p{Z}\\u0009-\\u000D\\u0085";
    private static final Pattern PIECES = Pattern.compile("'s|'t|'re|'ve|'m|'ll|'d| ?\\p{L}+| ?\\p{N}+| ?[^"+WS+"\\p{L}\\p{N}]+|["+WS+"]+(?![^"+WS+"])|["+WS+"]+");
    NanoTokenizer(Path path) throws Exception {
        Arrays.fill(decodeByte,-1);
        int extra=256;
        for(int b=0;b<256;b++){
            int cp=((b>=33&&b<=126)||(b>=161&&b<=172)||(b>=174))?b:extra++;
            bytes[b]=String.valueOf((char)cp);decodeByte[cp]=b;
        }
        JSONObject root=new JSONObject(new String(Files.readAllBytes(path),StandardCharsets.UTF_8));
        JSONObject model=root.getJSONObject("model");
        if(!"BPE".equals(model.getString("type")))throw new IOException("Unsupported tokenizer");
        JSONObject v=model.getJSONObject("vocab");
        for(Iterator<String> it=v.keys();it.hasNext();){String s=it.next();int id=v.getInt(s);vocab.put(s,id);reverse[id]=s;}
        JSONArray m=model.getJSONArray("merges");
        for(int i=0;i<m.length();i++){JSONArray pair=m.getJSONArray(i);ranks.put(key(pair.getString(0),pair.getString(1)),i);}
    }
    private static String key(String a,String b){return a+'\u0000'+b;}
    long[] encode(String text) {
        String s=Normalizer.normalize(text,Normalizer.Form.NFC);
        Matcher matcher=PIECES.matcher(s);List<Long> ids=new ArrayList<>();
        int pos=0;
        while(matcher.find()){
            if(matcher.start()!=pos)throw new IllegalArgumentException("Unmatched tokenizer input");
            pos=matcher.end();List<String> parts=new ArrayList<>();
            for(byte b:matcher.group().getBytes(StandardCharsets.UTF_8))parts.add(bytes[b&255]);
            while(parts.size()>1){
                int best=Integer.MAX_VALUE;String left=null,right=null;
                for(int i=0;i<parts.size()-1;i++){Integer rank=ranks.get(key(parts.get(i),parts.get(i+1)));
                   if(rank!=null&&rank<best){best=rank;left=parts.get(i);right=parts.get(i+1);}}
                if(left==null)break;
                List<String> merged=new ArrayList<>();
                for(int i=0;i<parts.size();i++){
                    if(i+1<parts.size()&&left.equals(parts.get(i))&&right.equals(parts.get(i+1))){merged.add(left+right);i++;}
                    else merged.add(parts.get(i));
                }
                parts=merged;
            }
            for(String p:parts)ids.add((long)vocab.getOrDefault(p,0));
        }
        if(pos!=s.length())throw new IllegalArgumentException("Tokenizer incomplete");
        long[] result=new long[ids.size()];for(int i=0;i<result.length;i++)result[i]=ids.get(i);return result;
    }
    String decode(List<Integer> ids) throws IOException {
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        for(int id:ids){
            if(id<6)continue;
            if(id>=reverse.length||reverse[id]==null)throw new IOException("Unknown output token");
            String s=reverse[id];for(int i=0;i<s.length();i++){int c=s.charAt(i);if(c>=decodeByte.length||decodeByte[c]<0)throw new IOException("Invalid byte-level token");out.write(decodeByte[c]);}
        }
        return new String(out.toByteArray(),StandardCharsets.UTF_8);
    }
}
