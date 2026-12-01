package ru.nvra.app.browser;
import ru.nvra.app.R;
import android.net.Uri;
import java.net.IDN;
import java.util.Locale;

/** Separates navigation URLs from search text; never admits active or local schemes. */
final class BrowserAddress {
    static String url(String input){
        if(input==null)throw new IllegalArgumentException("Введи адрес");String s=input.trim();
        if(s.isEmpty()||s.length()>16384||s.matches("(?s).*[\\p{Cntrl}\\p{Cf}].*"))throw new IllegalArgumentException("Проверь адрес сайта");
        if(!s.matches("(?i)^https?://.*")){
            if(s.matches("(?i)^[a-z][a-z0-9+.-]*:.*")&&!s.matches("^[^/: ]+:[0-9]{1,5}([/?#].*)?$"))throw new IllegalArgumentException("Эта схема ссылки не поддерживается");
            s="https://"+s;
        }
        Uri u=Uri.parse(s.replace(" ","%20"));String scheme=u.getScheme(),host=u.getHost();
        if(host==null||host.isEmpty()||u.getUserInfo()!=null||!("https".equalsIgnoreCase(scheme)||"http".equalsIgnoreCase(scheme)))throw new IllegalArgumentException("Нужен адрес HTTP или HTTPS без пароля в ссылке");
        try{if(host.indexOf(':')<0){String ascii=IDN.toASCII(host,IDN.USE_STD3_ASCII_RULES).toLowerCase(Locale.ROOT);if(ascii.length()>253||ascii.contains(".."))throw new IllegalArgumentException();host=ascii;}}
        catch(Exception e){throw new IllegalArgumentException("Проверь имя сайта");}
        String rawAuthority=u.getEncodedAuthority();if(rawAuthority.startsWith("[")){if(!rawAuthority.matches("^\\[[^]]+\\](:[0-9]{1,5})?$"))throw new IllegalArgumentException("Проверь порт");}else if(rawAuthority.contains(":")&&!rawAuthority.matches("^[^:]+:[0-9]{1,5}$"))throw new IllegalArgumentException("Проверь порт");
        int port;try{port=u.getPort();}catch(Exception e){throw new IllegalArgumentException("Проверь порт");}
        if(port==0||port>65535)throw new IllegalArgumentException("Проверь порт");
        String authority=(host.indexOf(':')>=0&&!host.startsWith("[")?"["+host+"]":host)+(port>=0?":"+port:"");
        String result=u.buildUpon().scheme(scheme.toLowerCase(Locale.ROOT)).encodedAuthority(authority).build().toString();try{if(new java.net.URI(result).getHost()==null)throw new Exception();}catch(Exception e){throw new IllegalArgumentException("Проверь адрес сайта");}return result;
    }
    static String input(String value,String engine){
        String s=value==null?"":value.trim();if(s.isEmpty()||s.length()>2048)throw new IllegalArgumentException("Введи адрес или поисковый запрос");
        boolean scheme=s.matches("(?i)^[a-z][a-z0-9+.-]*:.*");
        boolean operator=s.matches("(?i)^(site|intitle|inurl|filetype|before|after):.*");
        if(scheme&&!operator)return url(s);
        boolean address=!s.matches("(?s).*\\s.*")&&(s.matches("^[^/]+\\.[^/]+([/?#].*)?$")||s.matches("(?i)^localhost(:[0-9]+)?([/?#].*)?$")||s.startsWith("["));
        if(address)return url(s);
        String prefix="nuvora".equals(engine)?"https://nvra.pro/find?q=":"google".equals(engine)?"https://www.google.com/search?q=":"duckduckgo".equals(engine)?"https://duckduckgo.com/?q=":"https://yandex.ru/search/?text=";
        return prefix+Uri.encode(s);
    }
    static String host(String url){try{return Uri.parse(url).getHost();}catch(Exception e){return "";}}
    static String display(String url){return url!=null&&url.startsWith("https://")?url.substring(8):url==null?"":url;}
    static String filename(String suggested){String s=suggested==null?"Файл":suggested.replaceAll("[\\p{Cntrl}\\p{Cf}/\\\\:*?\"<>|]","_").trim();if(s.isEmpty()||s.equals(".")||s.equals(".."))s="Файл";return s.length()>120?s.substring(0,120):s;}
}
