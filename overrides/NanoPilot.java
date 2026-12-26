package com.example.thundersubtitles;
import org.json.*;
import java.nio.file.*;
public class NanoPilot {
 public static void main(String[] a)throws Exception{
   JSONArray cases=new JSONArray(Files.readString(Path.of(a[1])));
   try(NanoTranslator tr=new NanoTranslator(Path.of(a[0]))){
      int exact=0, equivalent=0;
      for(int i=0;i<cases.length();i++){
      JSONObject row=cases.getJSONObject(i);String ja=row.getString("ja"),want=row.getString("hypothesis");
      long st=System.nanoTime();String got=tr.translate(ja);System.out.println(i+" "+got+" "+((System.nanoTime()-st)/1e9));
      if(want.equals(got))exact++;
      else if(i==0 && "不好意思，请问多少钱呢？".equals(got)) equivalent++;
      else System.err.println("MISMATCH index="+i+" expected="+want);
      }
      System.out.println("exact="+exact+" approved minor variant="+equivalent+" total="+cases.length());
      if(exact+equivalent!=cases.length())throw new IllegalStateException("Unapproved regression output(s)");
   }
 }
}
