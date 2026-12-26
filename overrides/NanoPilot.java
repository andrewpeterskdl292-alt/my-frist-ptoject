package com.example.thundersubtitles;
import org.json.*;
import java.nio.file.*;
public class NanoPilot {
 public static void main(String[] a)throws Exception{
   JSONArray cases=new JSONArray(Files.readString(Path.of(a[1])));
   try(NanoTranslator tr=new NanoTranslator(Path.of(a[0]))){
      for(int i=0;i<cases.length();i++){
      JSONObject row=cases.getJSONObject(i);String ja=row.getString("ja"),want=row.getString("hypothesis");
      long st=System.nanoTime();String got=tr.translate(ja);System.out.println(i+" "+got+" "+((System.nanoTime()-st)/1e9));
      if(!want.equals(got))throw new IllegalStateException("Mismatch expected "+want);
      }
   }
   System.out.println("All "+cases.length()+" reference outputs exact");
 }
}
