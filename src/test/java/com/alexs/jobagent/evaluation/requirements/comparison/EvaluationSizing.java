package com.alexs.jobagent.evaluation.requirements.comparison;

import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.*;

/** A conservative byte-based token upper envelope, not a measured tokenizer count. */
final class EvaluationSizing {
    static final int OVERHEAD = 1024, OUTPUT = 8192, SMALL_CONTEXT = 16384, LARGE_CONTEXT = 32768;
    static final int CLOUD_CONTEXT = 1_000_000, STANDARD_INPUT_LIMIT = 100_000;
    record Size(int sourceBytes,int promptBytes,int overhead,int inputUpper,int outputReserved,int totalUpper,int localContext,BigDecimal cloudReservation) {}
    static int bytes(String text){return text.getBytes(StandardCharsets.UTF_8).length;}
    static Size size(String text){
        int source=bytes(text), prompt=bytes(PROMPT), input=Math.addExact(Math.addExact(source,prompt),OVERHEAD);
        int total=Math.addExact(input,OUTPUT);
        int context=total<=SMALL_CONTEXT?SMALL_CONTEXT:LARGE_CONTEXT;
        if(total>context || total>CLOUD_CONTEXT || input>STANDARD_INPUT_LIMIT) throw new IllegalArgumentException("CONTEXT_LIMIT");
        // Request is bounded below the long-context pricing threshold. The wire request selects standard_only.
        BigDecimal reserve=LiveModelTransport.estimate(input,OUTPUT);
        return new Size(source,prompt,OVERHEAD,input,OUTPUT,total,context,reserve);
    }
    static Pin cloud(Size size){return new Pin(Provider.ANTHROPIC,"claude-haiku-5-5",null,null,null,false,"medium",LiveModelTransport.API_VERSION,null,null,
        size.outputReserved(),LiveModelTransport.TIMEOUT,0,size.inputUpper(),size.cloudReservation());}
    static Pin local(Size size,LiveModelTransport.LocalModel model,int context){
        if(context<size.totalUpper() || context>model.nativeContext())throw new IllegalArgumentException("CONTEXT_LIMIT");
        return new Pin(Provider.OLLAMA,"qwen3:14b",model.digest(),model.quantisation(),context,false,null,model.runtimeVersion(),0d,7L,
            size.outputReserved(),LiveModelTransport.TIMEOUT,0,size.inputUpper(),BigDecimal.ZERO);
    }
}
