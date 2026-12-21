package com.alexs.jobagent.evaluation.requirements.comparison;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.MessageDigest;
import java.util.*;
import tools.jackson.databind.JsonNode;
import static com.alexs.jobagent.evaluation.requirements.comparison.ModelProtocol.JSON;

final class ExperimentFiles {
    private ExperimentFiles(){}
    static String sha(byte[] bytes){try{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));}catch(Exception impossible){throw new IllegalStateException("SHA256_UNAVAILABLE");}}
    static Path outsideGit(Path path)throws IOException{
        if(!path.isAbsolute())throw new IOException("PRIVATE_PATH_REQUIRED");Path real=path.toRealPath();
        for(var candidate:List.of(path.normalize(),real))for(Path parent=candidate;parent!=null;parent=parent.getParent())if(Files.exists(parent.resolve(".git"),LinkOption.NOFOLLOW_LINKS))throw new IOException("OUTSIDE_GIT_REQUIRED");return real;
    }
    static Path privateDirectory(Path path)throws IOException{
        Path real=outsideGit(path);if(!Files.isDirectory(real)||!Files.getPosixFilePermissions(real).equals(PosixFilePermissions.fromString("rwx------")))throw new IOException("PRIVATE_DIRECTORY_REQUIRED");return real;
    }
    static byte[] readInput(Path input,String expected)throws IOException{
        Path real=outsideGit(input);if(!Files.isRegularFile(real)||!Files.getPosixFilePermissions(real).equals(PosixFilePermissions.fromString("rw-------")))throw new IOException("PRIVATE_INPUT_REQUIRED");
        byte[] bytes;try(var stream=Files.newInputStream(real)){bytes=stream.readNBytes(16_000_001);}if(bytes.length>16_000_000||!sha(bytes).equals(expected))throw new IOException("INPUT_DIGEST_MISMATCH");return bytes;
    }
    static void write(Path path,byte[] content)throws IOException{
        try(var channel=FileChannel.open(path,Set.of(StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE),PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")))){var data=ByteBuffer.wrap(content);while(data.hasRemaining())channel.write(data);channel.force(true);}
    }
    static byte[] canonical(Object value){return JSON.writeValueAsBytes(sort(JSON.valueToTree(value)));}
    private static JsonNode sort(JsonNode node){
        if(node.isObject()){var result=JSON.createObjectNode();node.properties().stream().sorted(Map.Entry.comparingByKey()).forEach(e->result.set(e.getKey(),sort(e.getValue())));return result;}
        if(node.isArray()){var result=JSON.createArrayNode();node.forEach(v->result.add(sort(v)));return result;}
        return node;
    }
    static void ensure(Path path,byte[] content)throws IOException{
        try{write(path,content);}catch(FileAlreadyExistsException exists){if(!Files.isRegularFile(path,LinkOption.NOFOLLOW_LINKS)||!Arrays.equals(Files.readAllBytes(path),content))throw new IOException("IMMUTABLE_PLAN_MISMATCH");}
    }
}
