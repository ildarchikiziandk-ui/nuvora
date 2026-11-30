package pro.nuvora.os;
import org.json.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
/** Tiny offline snapshot selected from an independently verified upstream index. */
final class StoreCatalog {
    static JSONObject choose(JSONObject app,int sdk,String[] abis){JSONObject best=null;JSONArray versions=app.optJSONArray("versions");if(versions==null)return null;List<String> device=Arrays.asList(abis);for(int i=0;i<versions.length();i++){JSONObject v=versions.optJSONObject(i);if(v==null||v.optInt("minSdkVersion",999)>sdk)continue;JSONArray nativeCode=v.optJSONArray("abis");boolean supported=nativeCode==null||nativeCode.length()==0;if(nativeCode!=null)for(int j=0;j<nativeCode.length();j++)if(device.contains(nativeCode.optString(j)))supported=true;if(supported&&(best==null||v.optLong("versionCode")>best.optLong("versionCode")))best=v;}return best;}
    static String hex(byte[] bytes){StringBuilder b=new StringBuilder();for(byte v:bytes)b.append(String.format(Locale.ROOT,"%02x",v&255));return b.toString();}
    static void verifiedCopy(InputStream in,OutputStream out,long expected,String hash) throws Exception {if(expected<=0||expected>256L*1024*1024||!hash.matches("[0-9a-f]{64}"))throw new IOException("Неверные метаданные");MessageDigest digest=MessageDigest.getInstance("SHA-256");byte[] buffer=new byte[65536];long total=0;int n;while((n=in.read(buffer))!=-1){if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();total+=n;if(total>expected)throw new IOException("Размер загрузки превышен");out.write(buffer,0,n);digest.update(buffer,0,n);}if(total!=expected||!hex(digest.digest()).equals(hash))throw new IOException("Контрольная сумма или размер не совпали");}
}
