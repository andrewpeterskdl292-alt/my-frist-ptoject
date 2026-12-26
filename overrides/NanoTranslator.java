package com.example.thundersubtitles;
import ai.onnxruntime.*;
import java.io.*;
import java.nio.*;
import java.nio.file.Path;
import java.util.*;

final class NanoTranslator implements AutoCloseable {
    private final OrtEnvironment env=OrtEnvironment.getEnvironment();
    private OrtSession encoder,cross,decoder;
    private OrtSession.SessionOptions options;
    private final NanoTokenizer tokenizer;
    private static final long[] CONV={12,1,3,1792}, SSM={12,1,24,128,64};
    NanoTranslator(Path dir) throws Exception {
        tokenizer=new NanoTokenizer(dir.resolve("tokenizer.json"));
        try {
            options=new OrtSession.SessionOptions();
            options.setIntraOpNumThreads(4);options.setInterOpNumThreads(1);
            encoder=env.createSession(dir.resolve("encoder.onnx").toString(),options);
            cross=env.createSession(dir.resolve("cross_kv.onnx").toString(),options);
            decoder=env.createSession(dir.resolve("decoder_step.onnx").toString(),options);
        }catch(Exception | LinkageError e){close();throw e;}
    }
    NanoTokenizer tokenizer(){return tokenizer;}
    private static Map<String,OnnxTensor> inputs(Object... values) {
        Map<String,OnnxTensor> m=new HashMap<>();
        for(int i=0;i<values.length;i+=2)m.put((String)values[i],(OnnxTensor)values[i+1]);
        return m;
    }
    private OnnxTensor tensor(long[] ids)throws OrtException{return OnnxTensor.createTensor(env,LongBuffer.wrap(ids),new long[]{1,ids.length});}
    private OnnxTensor zeros(long[] shape)throws OrtException{
        int n=1;for(long d:shape)n=Math.multiplyExact(n,(int)d);
        return OnnxTensor.createTensor(env,FloatBuffer.wrap(new float[n]),shape);
    }
    synchronized String translate(String text)throws Exception{
        long[] tok=tokenizer.encode(text);
        if(tok.length==0)return "";
        if(tok.length>512)throw new IOException("Utterance too long");
        long[] ids=Arrays.copyOf(tok,tok.length+1);ids[tok.length]=2;
        long[] mask=new long[ids.length]; Arrays.fill(mask,1);
        boolean[][][][] bm=new boolean[1][1][1][ids.length];Arrays.fill(bm[0][0][0],true);
        try(OnnxTensor input=tensor(ids);OnnxTensor attention=tensor(mask);
            OnnxTensor crossMask=OnnxTensor.createTensor(env,bm);
            OrtSession.Result enc=encoder.run(inputs("input_ids",input,"attention_mask",attention));
            OrtSession.Result kv=cross.run(inputs("encoder_hidden_states",(OnnxTensor)enc.get(0)));
            OnnxTensor c0=zeros(CONV);OnnxTensor s0=zeros(SSM)){
            OrtSession.Result prev=null;
            List<Integer> output=new ArrayList<>();
            try{
                int next=1;
                for(int step=0;step<128;step++){
                    if(Thread.currentThread().isInterrupted())throw new InterruptedException();
                    try(OnnxTensor one=tensor(new long[]{next})){
                        OrtSession.Result cur=decoder.run(inputs("dec_token_id",one,"cross_mask",crossMask,
                          "all_k_enc",(OnnxTensor)kv.get(0),"all_v_enc",(OnnxTensor)kv.get(1),
                          "all_conv_states",prev==null?c0:(OnnxTensor)prev.get(1),
                          "all_ssm_states",prev==null?s0:(OnnxTensor)prev.get(2)));
                        if(prev!=null)prev.close();prev=cur;
                        FloatBuffer logits=((OnnxTensor)cur.get(0)).getFloatBuffer();
                        if(logits==null||logits.remaining()!=65536)throw new IOException("Unexpected logits");
                        float max=Float.NEGATIVE_INFINITY;next=-1;
                        for(int i=0;i<65536;i++){float f=logits.get();if(f>max){max=f;next=i;}}
                        if(next==2)return tokenizer.decode(output);
                        if(next<6)throw new IOException("Invalid generated token");
                        output.add(next);
                    }
                }
                throw new IOException("Translation did not finish");
            }finally{if(prev!=null)prev.close();}
        }
    }
    public synchronized void close(){
        for(OrtSession s:new OrtSession[]{decoder,cross,encoder})if(s!=null)try{s.close();}catch(Exception ignored){}
        decoder=cross=encoder=null;
        if(options!=null){try{options.close();}catch(Exception ignored){} options=null;}
    }
}
